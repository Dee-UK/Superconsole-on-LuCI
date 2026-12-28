// Package control is the common T830 and ZTE change engine: plan, submit, apply, read
// back, result. A separate job process does the work, because rpcd's call limit is
// shorter than a change can take, and a separate guard process limits how long it runs.
//
// The rules this enforces come from what the modem has done:
//
//   - A plan names the state it was based on, and is refused if that state has moved.
//   - The prior state is on flash before the first write.
//   - A write that times out may still have taken effect. It is never sent again, and
//     only a read can say what happened.
//   - An operation found unfinished is checked against the modem and reported. It is
//     never run again.
//   - An acknowledgement is not reported as an effect.
package control

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"syscall"
	"time"

	"modemctl/contract"
)

// KindRestore puts back what the newest operation changed.
const KindRestore = "restore_config"

// What an operation does when a write is accepted but readback does not show it.
const (
	Acknowledge = "acknowledge" // report it as accepted, without proof
	Restore     = "restore"     // put the prior state back
)

// How a read compares with what was wanted.
const (
	matched    = "matched"
	unproven   = "unproven" // a wanted setting has no readback
	differs    = "differs"
	unreadable = "unreadable"
)

const (
	writeBound = 35 * time.Second // the longest a real ubus or AT write can take
	guardSpare = 30 * time.Second
	guardWaits = 100 // ticks allowed for a lock to come free
)

// ErrRefused marks a write the modem definitely did not act on. Any other write
// error leaves its effect unknown.
var ErrRefused = errors.New("refused by the modem")

// State is a modem's settings by name. A setting with no readback is left out.
type State map[string]string

// Device is everything the framework touches. Write must be bounded, except that
// the guard deals with one that is not.
type Device interface {
	Read() (State, error)
	Write(key, value string) error
	Connected() (bool, error)
}

// Prover is for a Device where reading a setting back does not show it took effect.
// A cell lock is the case: ZTE stores the request whether or not the modem obeys it.
type Prover interface {
	Proves(change contract.Change) (bool, error)
}

// Operation is a planned change. Changes are written in order, and restored in the
// same order, because the modem has ordering rules.
type Operation struct {
	Kind     string            `json:"kind"`
	Summary  []string          `json:"summary"`
	Changes  []contract.Change `json:"changes"`
	Disrupts bool              `json:"disrupts"`
	Unproven string            `json:"unproven"` // Acknowledge or Restore
	Polls    int               `json:"polls"`
	Interval time.Duration     `json:"interval"`
	Settle   time.Duration     `json:"settle"` // how long the connection has to return
	Guard    time.Duration     `json:"guard"`  // zero derives it from the bounds above
	// Fallback is what to restore for a setting with no readback, whose prior value
	// cannot be known.
	Fallback map[string]string `json:"fallback,omitempty"`
	// Restarts means this operation ends the processes running it, so success can
	// only be seen afterwards, and it can never be restored.
	Restarts bool `json:"restarts,omitempty"`
	// RestoreInterrupted is opt-in for owned multi-step settings transactions.
	RestoreInterrupted bool `json:"restore_interrupted,omitempty"`
	// PreserveOnDisconnect retains an intentional lock even if it loses service.
	// It does not turn a rejected write or failed readback into verified success.
	PreserveOnDisconnect bool `json:"preserve_on_disconnect,omitempty"`
	// Data is a Task's request.
	Data map[string]any `json:"data,omitempty"`
}

// limit is how long the guard allows. Every step is bounded, so a job past this has
// stopped making progress.
func (o Operation) limit() time.Duration {
	if o.Guard > 0 {
		return o.Guard
	}
	polls := time.Duration(o.Polls) * o.Interval
	return 2*(time.Duration(len(o.Changes))*writeBound+polls+o.Settle) + guardSpare
}

// Planner turns a request into an operation against the state just read. It must not
// touch the modem.
type Planner func(kind string, data map[string]any, state State) (Operation, error)

// Task is a long operation that is not a list of settings, such as a scan. It runs
// in the job process, under the guard, and has nothing to restore.
type Task struct {
	ID       string
	Data     map[string]any
	Progress func(string)
}

// Worker runs a Task. The Outcome's Recovery is added afterwards for anything that
// Disrupts the connection.
type Worker func(Task) contract.Outcome

// Refusal is a stable reason an operation was not started.
type Refusal struct{ Code, Message string }

func (r Refusal) Error() string { return r.Message }

// Engine runs operations. Spawn starts this program detached as "job" or "guard",
// passing it a lock that stays held across the hand-over.
type Engine struct {
	Store  Store
	Device Device
	Plans  Planner
	Spawn  func(verb, id string, lock *os.File) error
	Tick   time.Duration // how often the guard looks
	// Workers run the kinds that are Tasks. Everything else is a list of Changes.
	Workers map[string]Worker
}

// Hash identifies a state, so that a plan can be refused if it has moved.
func Hash(state State) string {
	raw, _ := json.Marshal(state) // maps marshal in key order
	sum := sha256.Sum256(raw)
	return hex.EncodeToString(sum[:])
}

func (e *Engine) operation(kind string, data map[string]any, state State) (Operation, error) {
	plan := e.restoring
	if kind != KindRestore {
		plan = func(state State) (Operation, error) { return e.Plans(kind, data, state) }
	}
	op, err := plan(state)
	if err == nil && len(op.Changes) == 0 && e.Workers[op.Kind] == nil {
		return op, Refusal{"no_change", "There is nothing to change."}
	}
	return op, err
}

// restoring plans a return to the state the newest change recorded. Tasks changed no
// settings, so they are passed over, and a restart ends what can be restored.
func (e *Engine) restoring(state State) (Operation, error) {
	none := Refusal{"no_change", "There is no previous state to restore."}
	ids, err := e.Store.ids()
	if err != nil {
		return Operation{}, none
	}
	for i := len(ids) - 1; i >= 0; i-- {
		entry, err := e.Store.load(ids[i])
		if err != nil || entry.Operation.Restarts {
			return Operation{}, none
		}
		if len(entry.Operation.Changes) == 0 {
			continue
		}
		op := entry.Operation
		op.Kind, op.Summary, op.Changes = KindRestore, []string{"Restore the previous settings"}, nil
		for _, c := range entry.Operation.Changes {
			prior, known := entry.Prior[c.Key]
			if known && state[c.Key] != prior {
				op.Changes = append(op.Changes, contract.Change{Key: c.Key, From: state[c.Key], To: prior})
			}
		}
		return op, nil
	}
	return Operation{}, none
}

// Plan describes a change. It only reads.
func (e *Engine) Plan(kind string, data map[string]any) (contract.Plan, error) {
	state, err := e.Device.Read()
	if err != nil {
		return contract.Plan{}, Refusal{"backend_unavailable", "The modem did not answer."}
	}
	op, err := e.operation(kind, data, state)
	if err != nil {
		return contract.Plan{}, err
	}
	hash := Hash(state)
	raw, _ := json.Marshal(op.Changes)
	sum := sha256.Sum256(append(raw, kind+hash...))
	return contract.Plan{ID: hex.EncodeToString(sum[:8]), Kind: kind, Summary: op.Summary, Changes: op.Changes, Disrupts: op.Disrupts, StateHash: hash}, nil
}

// Submit starts a planned change, and returns before the first write. The operation
// is planned again from the state it checked, so that what runs is what was reviewed.
func (e *Engine) Submit(kind string, data map[string]any, stateHash string) (contract.Job, error) {
	lock, err := e.acquire()
	if err != nil {
		return contract.Job{}, err
	}
	defer lock.Close()
	if e.reconcile() {
		return contract.Job{}, Refusal{"unresolved_operation", "An interrupted change has not been checked yet, because the modem cannot be read."}
	}
	state, err := e.Device.Read()
	if err != nil {
		return contract.Job{}, Refusal{"backend_unavailable", "The modem did not answer."}
	}
	op, err := e.operation(kind, data, state)
	if err != nil {
		return contract.Job{}, err
	}
	// A Task changes no settings, so there is no state for it to go stale against.
	if len(op.Changes) > 0 && Hash(state) != stateHash {
		return contract.Job{}, Refusal{"stale_plan", "The modem's settings have changed since this was reviewed."}
	}
	now := time.Now()
	id, err := newID(now)
	if err != nil {
		return contract.Job{}, err
	}
	entry := &Entry{Schema: schema, ID: id, Operation: op, Prior: state, Phase: phasePrepared, State: contract.JobPending, StartedAt: now.Unix()}
	if err := e.Store.save(entry); err != nil {
		return contract.Job{}, err
	}
	if err := e.Spawn("job", id, lock); err != nil {
		e.finish(entry, contract.JobFinished, contract.Outcome{Result: contract.ResultFailed, Detail: "The change could not start, so nothing was sent."})
	}
	return entry.job(), nil
}

// Direct runs one write with no readback while the caller waits, as raw AT does. It
// takes the same lock and leaves the same record as any change, so that it cannot
// overlap one, and a crash in the middle is reported like any other.
func (e *Engine) Direct(kind, summary string, send func() (string, error)) (string, error) {
	lock, err := e.acquire()
	if err != nil {
		return "", err
	}
	defer lock.Close()
	if e.reconcile() {
		return "", Refusal{"unresolved_operation", "An interrupted change has not been checked yet, because the modem cannot be read."}
	}
	state, err := e.Device.Read()
	if err != nil {
		return "", Refusal{"backend_unavailable", "The modem did not answer."}
	}
	now := time.Now()
	id, err := newID(now)
	if err != nil {
		return "", err
	}
	op := Operation{Kind: kind, Summary: []string{summary}, Changes: []contract.Change{{Key: kind, To: summary}}}
	entry := &Entry{Schema: schema, ID: id, Operation: op, Prior: state, Phase: phaseWriting, State: contract.JobRunning, PID: os.Getpid(), StartedAt: now.Unix()}
	if err := e.Store.save(entry); err != nil {
		return "", err
	}
	text, err := send()
	out := contract.Outcome{Result: contract.ResultAcknowledged, Detail: "Accepted. Raw commands have no readback."}
	if errors.Is(err, ErrRefused) {
		out = contract.Outcome{Result: contract.ResultFailed, Detail: "The modem refused this command."}
	} else if err != nil {
		out = contract.Outcome{Result: contract.ResultUnknown, Detail: "The modem gave no complete answer, so the effect is not known."}
	}
	e.finish(entry, contract.JobFinished, out)
	return text, err
}

// acquire takes the operation lock with no guard at work. A job and guard whose
// operation has finished leave within moments, so they are waited for: the next change
// must not be refused because the last ended just now. Anything unfinished is refused.
func (e *Engine) acquire() (*os.File, error) {
	for i := 0; i < guardWaits; i++ {
		lock, free, err := e.Store.take(operationLock)
		if err != nil {
			return nil, err
		}
		if free && !e.Store.watched() {
			return lock, nil
		}
		if free {
			lock.Close()
		}
		// An unfinished record with both free is for reconcile, so it cannot reach here.
		if entry, err := e.latest(); err != nil || entry == nil || !entry.finished() {
			return nil, Refusal{"operation_running", "Another change is still running."}
		}
		time.Sleep(e.tick())
	}
	return nil, Refusal{"operation_running", "Another change is still finishing."}
}

// HasRestore says whether there is a prior state to go back to.
func (e *Engine) HasRestore() bool {
	state, err := e.Device.Read()
	if err != nil {
		return false
	}
	return e.HasRestoreFor(state)
}

// HasRestoreFor avoids a second modem read when the caller already has its state.
func (e *Engine) HasRestoreFor(state State) bool {
	op, err := e.restoring(state)
	return err == nil && len(op.Changes) > 0
}

// Run is the job process, which holds the operation lock until it exits. A record
// past its first phase has already run, and is never run again.
func (e *Engine) Run(id string, lock *os.File) error {
	defer lock.Close()
	if _, err := lock.Stat(); err != nil {
		return errors.New("no operation lock")
	}
	entry, err := e.Store.load(id)
	if err != nil {
		return err
	}
	if entry.Phase != phasePrepared {
		return fmt.Errorf("%s has already run", id)
	}
	entry.Phase, entry.State, entry.PID = phaseRunning, contract.JobRunning, os.Getpid()
	if err := e.Store.save(entry); err != nil {
		return err
	}
	if err := e.startGuard(id); err != nil {
		e.finish(entry, contract.JobFinished, contract.Outcome{Result: contract.ResultFailed, Detail: "The safety timer could not start, so nothing was sent."})
		return err
	}
	if work := e.Workers[entry.Operation.Kind]; work != nil {
		entry.Phase = phaseWorking
		e.Store.save(entry)
		out := work(Task{ID: id, Data: entry.Operation.Data, Progress: func(note string) {
			entry.Note = note
			e.Store.save(entry)
		}})
		e.finish(entry, contract.JobFinished, e.recovered(entry, out))
		return nil
	}
	e.finish(entry, contract.JobFinished, e.apply(entry))
	return nil
}

// startGuard hands the guard its lock already held, so that nothing can mistake the
// moment before it runs for a job nobody is watching. The previous guard leaves
// within one tick of its operation finishing.
func (e *Engine) startGuard(id string) error {
	for i := 0; i < guardWaits; i++ {
		lock, free, err := e.Store.take(guardLock)
		if err != nil {
			return err
		}
		if free {
			defer lock.Close()
			return e.Spawn("guard", id, lock)
		}
		time.Sleep(e.tick())
	}
	return errors.New("the previous guard has not left")
}

func (e *Engine) tick() time.Duration { return max(e.Tick, time.Millisecond) }

func (e *Engine) finish(entry *Entry, state string, outcome contract.Outcome) {
	entry.Phase, entry.State, entry.Outcome = phaseFinished, state, &outcome
	e.Store.save(entry)
	e.Store.prune()
}

func (e *Engine) phase(entry *Entry, phase string) {
	entry.Phase = phase
	e.Store.save(entry)
}

// apply sends the writes and establishes what they did.
func (e *Engine) apply(entry *Entry) contract.Outcome {
	op := entry.Operation
	for i, c := range op.Changes {
		entry.Step = i
		e.phase(entry, phaseWriting)
		err := e.Device.Write(c.Key, c.To)
		if errors.Is(err, ErrRefused) {
			return e.undo(entry, "The modem refused "+c.Key+".")
		}
		// No answer says nothing about the effect, and sending it again could apply it
		// twice, so only a read decides whether to carry on.
		if err != nil && op.Restarts {
			return contract.Outcome{Result: contract.ResultUnknown, Detail: "The modem did not answer. It may still restart."}
		}
		if err != nil {
			if verdict := e.await(entry, State{c.Key: c.To}); verdict == differs || verdict == unreadable {
				return e.undo(entry, "The modem did not answer "+c.Key+", and does not show it.")
			}
		}
	}
	if op.Restarts {
		return contract.Outcome{Result: contract.ResultAcknowledged, Detail: "The modem accepted the restart."}
	}
	e.phase(entry, phaseVerifying)
	out := contract.Outcome{Result: contract.ResultVerified, Detail: "Read back and matched."}
	switch e.await(entry, entry.target()) {
	case matched:
	case unproven:
		out = contract.Outcome{Result: contract.ResultAcknowledged, Detail: "Accepted. This setting has no readback to prove it."}
	default:
		if op.Unproven == Restore {
			return e.undo(entry, "The modem accepted this but does not show it.")
		}
		out = contract.Outcome{Result: contract.ResultAcknowledged, Detail: "Accepted, but readback does not show it yet."}
	}
	if op.Disrupts {
		e.phase(entry, phaseRecovering)
		if !e.reconnects(entry) {
			if op.PreserveOnDisconnect {
				return contract.Outcome{Result: contract.ResultAcknowledged, Recovery: "unverified", Detail: "Requested setting retained. The connection did not return; restore or clear it explicitly if required."}
			}
			return e.undo(entry, "The connection did not return.")
		}
		out.Recovery = "verified"
	}
	if out.Result == contract.ResultVerified && !e.proven(entry) {
		if op.Unproven == Restore {
			return e.undo(entry, "The setting was stored, but its effect could not be verified.")
		}
		out.Result, out.Detail = contract.ResultAcknowledged, "Accepted and stored, but the modem is not shown to be obeying it."
	}
	return out
}

// proven asks the Device for evidence beyond readback, within the operation's polls.
func (e *Engine) proven(entry *Entry) bool {
	prover, ok := e.Device.(Prover)
	if !ok {
		return true
	}
	for _, c := range entry.Operation.Changes {
		shown := false
		for i := 0; !shown && i < max(entry.Operation.Polls, 1); i++ {
			if i > 0 {
				time.Sleep(entry.Operation.Interval)
			}
			shown, _ = prover.Proves(c)
		}
		if !shown {
			return false
		}
	}
	return true
}

// await reads until the modem shows what is wanted, for the operation's polls.
func (e *Engine) await(entry *Entry, want State) string {
	op := entry.Operation
	verdict := unreadable
	for i := 0; i < max(op.Polls, 1); i++ {
		if i > 0 {
			time.Sleep(op.Interval)
		}
		state, err := e.Device.Read()
		if err != nil {
			continue
		}
		if verdict = compare(state, want); verdict == matched || verdict == unproven {
			break
		}
	}
	return verdict
}

func compare(state, want State) string {
	verdict := matched
	for key, value := range want {
		got, known := state[key]
		if known && got != value {
			return differs
		}
		if !known {
			verdict = unproven
		}
	}
	return verdict
}

func (e *Engine) reconnects(entry *Entry) bool {
	op := entry.Operation
	wait := max(op.Interval, time.Millisecond)
	for deadline := time.Now().Add(op.Settle); ; time.Sleep(wait) {
		if up, err := e.Device.Connected(); err == nil && up {
			return true
		}
		if time.Now().After(deadline) {
			return false
		}
	}
}

// undo puts back whatever the modem no longer holds from the prior state. It writes
// nothing it cannot first read, because an unreadable modem may be mid-change.
func (e *Engine) undo(entry *Entry, why string) contract.Outcome {
	e.phase(entry, phaseRestoring)
	out := contract.Outcome{Result: contract.ResultFailed, Detail: why}
	state, err := e.Device.Read()
	if err != nil {
		out.Result = contract.ResultUnknown
		out.Detail = why + " The modem could not be read, so its settings are not known."
		return e.recovered(entry, out)
	}
	sent, blind := 0, false
	for _, c := range entry.Operation.Changes {
		prior, known := entry.Prior[c.Key]
		hidden := !known
		if hidden {
			prior, known = entry.Operation.Fallback[c.Key]
			blind = true
		}
		if !known || (!hidden && state[c.Key] == prior) {
			continue
		}
		sent++
		if err := e.Device.Write(c.Key, prior); err != nil {
			out.Detail = why + " The previous settings could not be restored."
			return e.recovered(entry, out)
		}
	}
	switch {
	case blind:
		out.Detail = why + " This setting has no readback, so what it holds now is not known."
	case sent == 0:
		out.Detail = why + " The previous settings are still in place."
	case e.await(entry, entry.prior()) == matched:
		if entry.Operation.RestoreInterrupted {
			copy := *entry
			copy.Operation = entry.Operation
			copy.Operation.Changes = nil
			for _, c := range entry.Operation.Changes {
				if old, known := entry.Prior[c.Key]; known {
					copy.Operation.Changes = append(copy.Operation.Changes, contract.Change{Key: c.Key, To: old})
				}
			}
			if !e.proven(&copy) {
				out.Detail = why + " Previous settings were selected, but their effect could not be confirmed."
				return e.recovered(entry, out)
			}
		}
		out.Restored = true
		out.Detail = why + " The previous settings were restored."
	default:
		out.Detail = why + " The previous settings could not be confirmed."
	}
	return e.recovered(entry, out)
}

func (e *Engine) recovered(entry *Entry, out contract.Outcome) contract.Outcome {
	if !entry.Operation.Disrupts {
		return out
	}
	out.Recovery = "unverified"
	if e.reconnects(entry) {
		out.Recovery = "verified"
	}
	return out
}

// reconcile checks anything a dead process left unfinished, and reports whether
// anything remains unchecked. It reads the modem and writes only to the journal. The
// caller holds the operation lock and has seen that no guard is watching.
func (e *Engine) reconcile() (unresolved bool) {
	ids, err := e.Store.ids()
	if err != nil {
		return true
	}
	for _, id := range ids {
		entry, err := e.Store.load(id)
		if err != nil {
			if e.Store.quarantine(id) != nil {
				unresolved = true
			}
			continue
		}
		if !entry.finished() && !e.resolve(entry) {
			unresolved = true
		}
	}
	return unresolved
}

// resolve records what an interrupted operation left behind. It is false if the
// modem cannot be read yet.
func (e *Engine) resolve(entry *Entry) bool {
	if entry.Phase == phasePrepared {
		e.finish(entry, contract.JobInterrupted, contract.Outcome{Result: contract.ResultFailed, Detail: "Interrupted before anything was sent."})
		return true
	}
	if len(entry.Operation.Changes) == 0 {
		out := contract.Outcome{Result: contract.ResultUnknown, Detail: "Interrupted before it finished."}
		if entry.Operation.Disrupts {
			out.Recovery = "unverified"
			if up, err := e.Device.Connected(); err == nil && up {
				out.Recovery = "verified"
			}
		}
		e.finish(entry, contract.JobInterrupted, out)
		return true
	}
	state, err := e.Device.Read()
	if err != nil {
		return false
	}
	out := contract.Outcome{Result: contract.ResultFailed}
	target, prior := compare(state, entry.target()), entry.prior()
	if entry.Operation.RestoreInterrupted && target == matched {
		if (entry.Operation.Disrupts && !e.reconnects(entry)) || !e.proven(entry) {
			e.finish(entry, contract.JobInterrupted, e.undo(entry, "The interrupted transaction's effect could not be verified."))
			return true
		}
	}
	if entry.Operation.RestoreInterrupted && target != matched && compare(state, prior) != matched {
		e.finish(entry, contract.JobInterrupted, e.undo(entry, "The transaction was interrupted before verification."))
		return true
	}
	switch {
	case entry.Operation.Restarts && compare(state, prior) == differs:
		out.Result, out.Detail = contract.ResultVerified, "The modem restarted."
	case entry.Operation.Restarts:
		out.Detail = "Interrupted. The modem did not restart."
	case target == matched:
		out.Result, out.Detail = contract.ResultVerified, "Interrupted, but the modem shows the change."
	case target == unproven:
		out.Result, out.Detail = contract.ResultUnknown, "Interrupted, and this setting has no readback."
	case len(prior) == len(entry.Operation.Changes) && compare(state, prior) == matched:
		out.Detail = "Interrupted. The modem still shows the previous settings."
	default:
		out.Detail = "Interrupted partway. The modem shows neither the old settings nor the new ones."
	}
	if entry.Operation.Disrupts {
		out.Recovery = "unverified"
		if up, err := e.Device.Connected(); err == nil && up {
			out.Recovery = "verified"
		}
	}
	e.finish(entry, contract.JobInterrupted, out)
	return true
}

// Guard is the independent timer. It acts as soon as the job dies, or at the limit
// if the job has stopped making progress. If the connection does not return it
// restores the prior state unless the planner explicitly preserves a deliberate
// setting through service loss. Otherwise it reports the interrupted operation.
func (e *Engine) Guard(id string, held *os.File) error {
	defer held.Close()
	if _, err := held.Stat(); err != nil {
		return errors.New("no guard lock")
	}
	entry, err := e.Store.load(id)
	if err != nil {
		return err
	}
	var lock *os.File
	free := false
	for deadline := time.Now().Add(entry.Operation.limit()); !free && time.Now().Before(deadline); {
		time.Sleep(e.tick())
		if entry, err = e.Store.load(id); err != nil || entry.finished() {
			return err
		}
		if lock, free, err = e.Store.take(operationLock); err != nil {
			return err
		}
	}
	if !free && entry.PID > 0 {
		syscall.Kill(entry.PID, syscall.SIGKILL)
	}
	for i := 0; !free && i < guardWaits; i++ {
		time.Sleep(e.tick())
		if lock, free, err = e.Store.take(operationLock); err != nil {
			return err
		}
	}
	if !free {
		return fmt.Errorf("%s: the operation lock was not released", id)
	}
	defer lock.Close()
	if entry, err = e.Store.load(id); err != nil || entry.finished() {
		return err
	}
	if entry.Operation.Disrupts && !entry.Operation.PreserveOnDisconnect && len(entry.Operation.Changes) > 0 && !e.reconnects(entry) {
		e.finish(entry, contract.JobInterrupted, e.undo(entry, "The change stopped and the connection did not return."))
		return nil
	}
	e.resolve(entry)
	return nil
}

func (e *Engine) latest() (*Entry, error) {
	ids, err := e.Store.ids()
	if err != nil || len(ids) == 0 {
		return nil, err
	}
	return e.Store.load(ids[len(ids)-1])
}

// Latest is the newest operation, checked first if everything working on it died. It
// is nil if there has been none.
func (e *Engine) Latest() (*contract.Job, error) {
	lock, free, err := e.Store.take(operationLock)
	if err != nil {
		return nil, err
	}
	abandoned := false
	if free {
		defer lock.Close()
		if abandoned = !e.Store.watched(); abandoned {
			e.reconcile()
		}
	}
	entry, err := e.latest()
	if err != nil || entry == nil {
		return nil, err
	}
	job := entry.job()
	if abandoned && !job.Done {
		job.State = contract.JobInterrupted
		job.Result = &contract.Outcome{Result: contract.ResultUnknown, Detail: "Interrupted. The modem cannot be read yet, so the result is not known."}
	}
	return &job, nil
}
