package control

import (
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"sort"
	"strings"
	"syscall"
	"time"

	"modemctl/contract"
)

const (
	schema        = 1
	operationLock = "operation.lock"
	guardLock     = "guard.lock"
	extension     = ".json"
)

// Phases of an operation. Each is durable before the step it names begins, so that
// an interrupted operation shows how far it got.
const (
	phasePrepared   = "prepared"
	phaseRunning    = "running"
	phaseWorking    = "working"
	phaseWriting    = "writing"
	phaseVerifying  = "verifying"
	phaseRecovering = "recovering"
	phaseRestoring  = "restoring"
	phaseFinished   = "finished"
)

var entryID = regexp.MustCompile(`^[0-9]{8}T[0-9]{6}\.[0-9]{9}-[0-9a-f]{8}$`)

// Entry is one operation's durable record. Only the holder of the operation lock
// writes it.
type Entry struct {
	Schema    int               `json:"schema"`
	ID        string            `json:"id"`
	Operation Operation         `json:"operation"`
	Prior     State             `json:"prior"`
	Phase     string            `json:"phase"`
	Step      int               `json:"step"`
	Note      string            `json:"note,omitempty"`
	PID       int               `json:"pid,omitempty"`
	State     string            `json:"state"`
	StartedAt int64             `json:"started_at"`
	Outcome   *contract.Outcome `json:"outcome,omitempty"`
}

func (e *Entry) finished() bool { return e.Phase == phaseFinished }

// target is what the modem should show if every write took effect.
func (e *Entry) target() State {
	want := State{}
	for _, c := range e.Operation.Changes {
		want[c.Key] = c.To
	}
	return want
}

// prior is what the changed settings held before, leaving out any with no readback.
func (e *Entry) prior() State {
	want := State{}
	for _, c := range e.Operation.Changes {
		if v, known := e.Prior[c.Key]; known {
			want[c.Key] = v
		}
	}
	return want
}

func (e *Entry) job() contract.Job {
	j := contract.Job{ID: e.ID, Kind: e.Operation.Kind, State: e.State, Done: e.finished(), StartedAt: e.StartedAt, Result: e.Outcome}
	switch e.Phase {
	case phaseWorking:
		j.Progress = e.Note
	case phaseWriting:
		j.Progress = fmt.Sprintf("Sending %d of %d", e.Step+1, len(e.Operation.Changes))
	case phaseVerifying:
		j.Progress = "Reading back"
	case phaseRecovering:
		j.Progress = "Waiting for the connection"
	case phaseRestoring:
		j.Progress = "Restoring the previous settings"
	}
	return j
}

// Store is the durable record of operations: one file each, always replaced whole,
// so that a crash leaves the previous version and never a partial one.
type Store struct {
	Dir  string
	Keep int // finished records to retain
}

func (s Store) path(id string) (string, error) {
	if !entryID.MatchString(id) {
		return "", fmt.Errorf("%q is not an operation", id)
	}
	return filepath.Join(s.Dir, id+extension), nil
}

func (s Store) prepare() error {
	if err := os.MkdirAll(s.Dir, 0o700); err != nil {
		return err
	}
	info, err := os.Lstat(s.Dir)
	if err != nil {
		return err
	}
	if !info.IsDir() {
		return fmt.Errorf("%s is not a directory", s.Dir)
	}
	return nil
}

func newID(now time.Time) (string, error) {
	suffix := make([]byte, 4)
	if _, err := rand.Read(suffix); err != nil {
		return "", err
	}
	return now.UTC().Format("20060102T150405.000000000") + "-" + hex.EncodeToString(suffix), nil
}

// save makes a record durable before returning. Nothing is sent to the modem until
// the record that describes it is on flash.
func (s Store) save(e *Entry) error {
	path, err := s.path(e.ID)
	if err != nil {
		return err
	}
	raw, err := json.Marshal(e)
	if err != nil {
		return err
	}
	temporary := path + ".new"
	f, err := os.OpenFile(temporary, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, 0o600)
	if err != nil {
		return err
	}
	_, err = f.Write(raw)
	if err == nil {
		err = f.Sync()
	}
	if closed := f.Close(); err == nil {
		err = closed
	}
	if err != nil {
		return err
	}
	if err := os.Rename(temporary, path); err != nil {
		return err
	}
	dir, err := os.Open(s.Dir)
	if err != nil {
		return err
	}
	defer dir.Close()
	return dir.Sync()
}

func (s Store) load(id string) (*Entry, error) {
	path, err := s.path(id)
	if err != nil {
		return nil, err
	}
	raw, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	var e Entry
	if err := json.Unmarshal(raw, &e); err != nil {
		return nil, err
	}
	if e.Schema != schema || e.ID != id {
		return nil, fmt.Errorf("%s: unexpected record", id)
	}
	return &e, nil
}

// ids lists every record, oldest first.
func (s Store) ids() ([]string, error) {
	found, err := os.ReadDir(s.Dir)
	if errors.Is(err, os.ErrNotExist) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	var ids []string
	for _, f := range found {
		if id, ok := strings.CutSuffix(f.Name(), extension); ok && entryID.MatchString(id) {
			ids = append(ids, id)
		}
	}
	sort.Strings(ids)
	return ids, nil
}

// quarantine sets aside a record that cannot be read, keeping it to examine, and
// leaves a finished one in its place that says so.
func (s Store) quarantine(id string) error {
	path, err := s.path(id)
	if err != nil {
		return err
	}
	if err := os.Rename(path, path+".bad"); err != nil {
		return err
	}
	return s.save(&Entry{Schema: schema, ID: id, Operation: Operation{Kind: "unknown"}, Phase: phaseFinished, State: contract.JobInterrupted,
		Outcome: &contract.Outcome{Result: contract.ResultUnknown, Detail: "This operation's record could not be read. Check the modem's settings."}})
}

// prune removes the oldest records beyond Keep. Only the newest can be unfinished,
// because a new operation refuses to start while another is unresolved.
func (s Store) prune() {
	ids, err := s.ids()
	if err != nil || s.Keep <= 0 {
		return
	}
	for i := 0; i < len(ids)-s.Keep; i++ {
		if path, err := s.path(ids[i]); err == nil {
			os.Remove(path)
		}
	}
}

// take tries for a lock, which passes to a child process with its file. The kernel
// releases it when the last holder dies, so these locks cannot go stale.
//
// The operation lock is held for a whole operation, and the guard lock for as long as
// a guard is watching. An unfinished record with both free means that everything
// working on it has died.
func (s Store) take(name string) (*os.File, bool, error) {
	if err := s.prepare(); err != nil {
		return nil, false, err
	}
	f, err := os.OpenFile(filepath.Join(s.Dir, name), os.O_CREATE|os.O_RDWR, 0o600)
	if err != nil {
		return nil, false, err
	}
	switch err := syscall.Flock(int(f.Fd()), syscall.LOCK_EX|syscall.LOCK_NB); {
	case err == nil:
		return f, true, nil
	case errors.Is(err, syscall.EWOULDBLOCK):
		f.Close()
		return nil, false, nil
	default:
		f.Close()
		return nil, false, err
	}
}

// watched reports whether a guard is alive.
func (s Store) watched() bool {
	f, free, err := s.take(guardLock)
	if err != nil {
		return false
	}
	if free {
		f.Close()
	}
	return !free
}

// Snapshot reads the latest matching journal record without running recovery.
func (s Store) Snapshot(kinds ...string) (*contract.Job, error) {
	ids, err := s.ids()
	if err != nil {
		return nil, err
	}
	for i := len(ids) - 1; i >= 0; i-- {
		entry, err := s.load(ids[i])
		if err != nil {
			return nil, err
		}
		if len(kinds) == 0 || slices.Contains(kinds, entry.Operation.Kind) {
			job := entry.job()
			return &job, nil
		}
	}
	return nil, nil
}
