package zte

import (
	"bytes"
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"reflect"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"testing"
	"time"

	"modemctl/contract"
	"modemctl/mc7510/sim"
)

// These scenarios drive a simmodem build the way rpcd does, as separate processes
// that really die. The simulated modem and the journal are the only shared state.

var (
	buildOnce sync.Once
	simBinary string
	buildErr  error
)

func built(t *testing.T) string {
	t.Helper()
	buildOnce.Do(func() {
		dir, err := os.MkdirTemp("", "sc")
		if err != nil {
			buildErr = err
			return
		}
		out := filepath.Join(dir, "sc-radio-mc7510")
		if raw, err := exec.Command("go", "build", "-tags", "simmodem", "-o", out, "../../cmd/sc-radio-mc7510").CombinedOutput(); err != nil {
			buildErr = fmt.Errorf("%v: %s", err, raw)
			return
		}
		simBinary = filepath.Join(dir, "superconsole.radio")
		buildErr = os.Symlink(out, simBinary)
	})
	if buildErr != nil {
		t.Fatal(buildErr)
	}
	return simBinary
}

type rig struct {
	t    *testing.T
	dir  string
	tick string // the guard's tick in ms, when a scenario needs it slower
	zte  bool   // simulated firmware behind the real device
	// scanHelper stands in for the native helper.
	scanHelper string
}

func start(t *testing.T, m sim.Modem) *rig {
	t.Helper()
	built(t)
	dir, err := os.MkdirTemp("", "sc")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { os.RemoveAll(dir) })
	if err := sim.Create(dir, m); err != nil {
		t.Fatal(err)
	}
	return &rig{t: t, dir: dir}
}

func (r *rig) modem() *sim.Modem {
	r.t.Helper()
	m, err := sim.Load(r.dir)
	if err != nil {
		r.t.Fatal(err)
	}
	return m
}

func (r *rig) fault(on, key, do string) {
	r.t.Helper()
	if err := sim.Update(r.dir, func(m *sim.Modem) { m.Faults = append(m.Faults, sim.Fault{On: on, Key: key, Do: do}) }); err != nil {
		r.t.Fatal(err)
	}
}

// call makes one rpcd call. Output waits for stdout to close, so a job left holding
// the pipe would show up here as a call that never returns.
func (r *rig) call(method string, body any) contract.Reply {
	r.t.Helper()
	raw, _ := json.Marshal(body)
	cmd := exec.Command(simBinary, "call", method)
	cmd.Stdin, cmd.Env = bytes.NewReader(raw), append(os.Environ(), "SC_SIM_DIR="+r.dir, "SC_SIM_TICK_MS="+r.tick)
	if r.zte {
		cmd.Env = append(cmd.Env, "SC_SIM_ZTE=1", "SC_SIM_HELPER="+r.scanHelper)
	}
	out, err := cmd.Output()
	if err != nil {
		r.t.Fatalf("%s: %v: %s", method, err, out)
	}
	var reply contract.Reply
	if err := json.Unmarshal(out, &reply); err != nil {
		r.t.Fatalf("%s: %s", method, out)
	}
	return reply
}

func decode[T any](t *testing.T, reply contract.Reply) T {
	t.Helper()
	var v T
	raw, _ := json.Marshal(reply.Value)
	if !reply.OK || json.Unmarshal(raw, &v) != nil {
		t.Fatalf("%+v %+v", reply, reply.Error)
	}
	return v
}

func request(extra map[string]any, changes ...[]string) map[string]any {
	data := map[string]any{"changes": changes}
	for k, v := range extra {
		data[k] = v
	}
	return map[string]any{"kind": "config", "data": data}
}

func (r *rig) plan(req map[string]any) contract.Plan {
	r.t.Helper()
	return decode[contract.Plan](r.t, r.call("plan_config", req))
}

func (r *rig) submit(req map[string]any) contract.Job {
	r.t.Helper()
	plan := r.plan(req)
	sent := map[string]any{"confirmed": true, "state_hash": plan.StateHash}
	for k, v := range req {
		sent[k] = v
	}
	return decode[contract.Job](r.t, r.call("submit", sent))
}

// job is what a page polling get_state sees.
func (r *rig) job() contract.Job {
	r.t.Helper()
	return decode[contract.Job](r.t, r.call("get_state", map[string]any{"area": "job"}))
}

func (r *rig) settled() contract.Job {
	r.t.Helper()
	deadline := time.Now().Add(20 * time.Second)
	for {
		job := r.job()
		if job.Done {
			return job
		}
		if time.Now().After(deadline) {
			r.t.Fatalf("still running: %+v", job)
		}
		time.Sleep(10 * time.Millisecond)
	}
}

func (r *rig) writes(want ...string) {
	r.t.Helper()
	if got := r.modem().Writes; !reflect.DeepEqual(got, want) && (len(got) != 0 || len(want) != 0) {
		r.t.Fatalf("writes %v, want %v", got, want)
	}
}

func (r *rig) settings(want map[string]string) {
	r.t.Helper()
	if got := r.modem().Settings; !reflect.DeepEqual(got, want) {
		r.t.Fatalf("settings %v, want %v", got, want)
	}
}

func outcome(t *testing.T, j contract.Job, state, result, recovery string, restored bool) {
	t.Helper()
	if j.State != state || j.Result == nil || j.Result.Result != result || j.Result.Recovery != recovery || j.Result.Restored != restored {
		t.Fatalf("%+v %+v", j, j.Result)
	}
}

func bands() sim.Modem {
	return sim.Modem{Settings: map[string]string{"sa": "1,3", "nsa": "1,3", "mode": "auto"}}
}

var both = [][]string{{"sa", "78"}, {"nsa", "78"}}

func TestAChangeIsVerifiedInOrder(t *testing.T) {
	r := start(t, bands())
	plan := r.plan(request(nil, both...))
	if len(plan.Changes) != 2 || plan.Changes[0].From != "1,3" || plan.Changes[0].To != "78" || len(r.modem().Writes) != 0 {
		t.Fatalf("%+v", plan)
	}
	r.submit(request(nil, both...))
	outcome(t, r.settled(), contract.JobFinished, contract.ResultVerified, "", false)
	r.writes("sa=78", "nsa=78")
}

func TestAMovedStateRefusesThePlan(t *testing.T) {
	r := start(t, bands())
	req := request(nil, both...)
	plan := r.plan(req)
	sim.Update(r.dir, func(m *sim.Modem) { m.Settings["mode"] = "lte" })
	req["confirmed"], req["state_hash"] = true, plan.StateHash
	if reply := r.call("submit", req); reply.OK || reply.Error.Code != "stale_plan" {
		t.Fatalf("%+v", reply)
	}
	r.writes()
}

func TestSubmitNeedsConfirmation(t *testing.T) {
	r := start(t, bands())
	req := request(nil, both...)
	req["state_hash"] = r.plan(req).StateHash
	if reply := r.call("submit", req); reply.OK || reply.Error.Code != "confirmation_required" {
		t.Fatalf("%+v", reply)
	}
	r.writes()
}

func TestNothingToChangeIsRefused(t *testing.T) {
	r := start(t, bands())
	if reply := r.call("plan_config", request(nil)); reply.OK || reply.Error.Code != "no_change" {
		t.Fatalf("%+v", reply)
	}
}

func TestOnlyOneChangeRuns(t *testing.T) {
	r := start(t, bands())
	r.fault("write", "sa", sim.Hang)
	req := request(map[string]any{"guard_ms": 1000}, both...)
	first := r.submit(req)
	plan := r.plan(request(nil, []string{"mode", "lte"}))
	reply := r.call("submit", map[string]any{"kind": "config", "data": request(nil, []string{"mode", "lte"})["data"], "confirmed": true, "state_hash": plan.StateHash})
	if reply.OK || reply.Error.Code != "operation_running" {
		t.Fatalf("%+v", reply)
	}
	if got := r.settled(); got.ID != first.ID {
		t.Fatalf("%+v", got)
	}
	r.writes()
}

func TestARefusedWriteStopsTheOperation(t *testing.T) {
	r := start(t, bands())
	r.fault("write", "sa", sim.Refuse)
	r.submit(request(nil, both...))
	outcome(t, r.settled(), contract.JobFinished, contract.ResultFailed, "", false)
	r.writes("sa=78")
	r.settings(bands().Settings)
}

func TestALaterRefusalRestoresEarlierWrites(t *testing.T) {
	r := start(t, bands())
	r.fault("write", "nsa", sim.Refuse)
	r.submit(request(nil, both...))
	outcome(t, r.settled(), contract.JobFinished, contract.ResultFailed, "", true)
	r.writes("sa=78", "nsa=78", "sa=1,3")
	r.settings(bands().Settings)
}

func TestATimedOutWriteIsNeverSentAgain(t *testing.T) {
	r := start(t, bands())
	r.fault("write", "sa", sim.TimeoutLost)
	r.submit(request(nil, both...))
	outcome(t, r.settled(), contract.JobFinished, contract.ResultFailed, "", false)
	r.writes("sa=78")
}

func TestATimedOutWriteThatTookEffectCarriesOn(t *testing.T) {
	r := start(t, bands())
	r.fault("write", "sa", sim.TimeoutApplied)
	r.submit(request(nil, both...))
	outcome(t, r.settled(), contract.JobFinished, contract.ResultVerified, "", false)
	r.writes("sa=78", "nsa=78")
}

func TestAnUnreadableModemGetsNoBlindWrites(t *testing.T) {
	r := start(t, bands())
	r.fault("write", "sa", sim.TimeoutDark)
	r.submit(request(nil, both...))
	outcome(t, r.settled(), contract.JobFinished, contract.ResultUnknown, "", false)
	r.writes("sa=78")
}

func TestAcceptedWithoutEffectIsOnlyAcknowledged(t *testing.T) {
	r := start(t, bands())
	r.fault("write", "sa", sim.Stick)
	r.submit(request(nil, []string{"sa", "78"}))
	outcome(t, r.settled(), contract.JobFinished, contract.ResultAcknowledged, "", false)
	r.writes("sa=78")
}

func TestAcceptedWithoutEffectCanRestore(t *testing.T) {
	r := start(t, bands())
	r.fault("write", "mode", sim.Stick)
	r.submit(request(map[string]any{"unproven": "restore"}, []string{"sa", "78"}, []string{"mode", "lte"}))
	outcome(t, r.settled(), contract.JobFinished, contract.ResultFailed, "", true)
	r.writes("sa=78", "mode=lte", "sa=1,3")
	r.settings(bands().Settings)
}

func TestASlowModemIsPolledNotRewritten(t *testing.T) {
	r := start(t, bands())
	r.fault("write", "sa", sim.Lag)
	r.submit(request(nil, []string{"sa", "78"}))
	outcome(t, r.settled(), contract.JobFinished, contract.ResultVerified, "", false)
	r.writes("sa=78")
}

func TestNoReadbackIsOnlyAcknowledged(t *testing.T) {
	m := bands()
	m.Settings["sa_lock"], m.Hidden = "0", []string{"sa_lock"}
	r := start(t, m)
	r.submit(request(nil, []string{"sa_lock", "5"}))
	outcome(t, r.settled(), contract.JobFinished, contract.ResultAcknowledged, "", false)
}

func TestALostConnectionIsRestored(t *testing.T) {
	r := start(t, bands())
	r.fault("write", "mode", sim.Drop)
	r.submit(request(map[string]any{"disrupts": true}, []string{"mode", "lte"}))
	outcome(t, r.settled(), contract.JobFinished, contract.ResultFailed, "verified", true)
	r.writes("mode=lte", "mode=auto")
}

func TestAConnectionThatNeverReturnsIsReported(t *testing.T) {
	r := start(t, bands())
	r.fault("write", "mode", sim.DropForever)
	r.submit(request(map[string]any{"disrupts": true}, []string{"mode", "lte"}))
	outcome(t, r.settled(), contract.JobFinished, contract.ResultFailed, "unverified", true)
}

func TestInterruptionsAreCheckedNeverReplayed(t *testing.T) {
	for name, c := range map[string]struct {
		fault, on, key, result string
		want                   []string
	}{
		"before the first write": {sim.CrashBefore, "write", "sa", contract.ResultFailed, nil},
		"after the first write":  {sim.CrashAfter, "write", "sa", contract.ResultFailed, []string{"sa=78"}},
		"before the last write":  {sim.CrashBefore, "write", "nsa", contract.ResultFailed, []string{"sa=78"}},
		"after the last write":   {sim.CrashAfter, "write", "nsa", contract.ResultVerified, []string{"sa=78", "nsa=78"}},
	} {
		t.Run(name, func(t *testing.T) {
			r := start(t, bands())
			r.fault(c.on, c.key, c.fault)
			r.submit(request(nil, both...))
			first := r.settled()
			outcome(t, first, contract.JobInterrupted, c.result, "", false)
			r.writes(c.want...)
			if again := r.settled(); !reflect.DeepEqual(again, first) {
				t.Fatalf("%+v", again)
			}
			r.writes(c.want...)
		})
	}
}

func TestInterruptedWhileWaitingForTheConnection(t *testing.T) {
	r := start(t, bands())
	r.fault("connected", "", sim.Crash)
	r.submit(request(map[string]any{"disrupts": true}, both...))
	outcome(t, r.settled(), contract.JobInterrupted, contract.ResultVerified, "verified", false)
	r.writes("sa=78", "nsa=78")
}

func (r *rig) kill(pattern string) {
	r.t.Helper()
	raw, _ := exec.Command("pgrep", "-f", pattern).Output()
	for _, line := range strings.Fields(string(raw)) {
		if pid, err := strconv.Atoi(line); err == nil {
			syscall.Kill(pid, syscall.SIGKILL)
		}
	}
}

// reaches waits for the job's progress to say this.
func (r *rig) reaches(progress string) {
	r.t.Helper()
	deadline := time.Now().Add(10 * time.Second)
	for r.job().Progress != progress {
		if time.Now().After(deadline) {
			r.t.Fatal("the job never reached: " + progress)
		}
		time.Sleep(5 * time.Millisecond)
	}
}

// gone waits for a process to have really died, so that its locks are free.
func (r *rig) gone(pattern string) {
	r.t.Helper()
	deadline := time.Now().Add(10 * time.Second)
	for {
		if raw, _ := exec.Command("pgrep", "-f", pattern).Output(); len(bytes.TrimSpace(raw)) == 0 {
			return
		}
		if time.Now().After(deadline) {
			r.t.Fatal("still running: " + pattern)
		}
		time.Sleep(5 * time.Millisecond)
	}
}

// A service stop kills everything in the view at once, which is the worst case: no
// guard is left, so the next read has to report it.
func TestAServiceStopLeavesAReport(t *testing.T) {
	r := start(t, bands())
	r.fault("write", "nsa", sim.Hang)
	job := r.submit(request(nil, both...))
	r.reaches("Sending 2 of 2")
	r.kill("guard " + job.ID)
	r.gone("guard " + job.ID)
	r.kill("job " + job.ID)
	r.gone("job " + job.ID)
	outcome(t, r.settled(), contract.JobInterrupted, contract.ResultFailed, "", false)
	r.settings(map[string]string{"sa": "78", "nsa": "1,3", "mode": "auto"})
	r.writes("sa=78")
}

func TestTheGuardEndsAStuckJob(t *testing.T) {
	r := start(t, bands())
	r.fault("write", "sa", sim.Hang)
	r.submit(request(map[string]any{"guard_ms": 200}, both...))
	r.reaches("Sending 1 of 2")
	outcome(t, r.settled(), contract.JobInterrupted, contract.ResultFailed, "", false)
	r.writes()
}

// The job has died and the guard has not looked yet. A page polling or a new change
// in that window must not take the operation from the guard, or nothing restores it.
func TestTheGuardRestoresALostConnection(t *testing.T) {
	r := start(t, bands())
	r.tick = "400"
	r.fault("write", "mode", sim.DropCrash)
	req := request(map[string]any{"disrupts": true}, []string{"mode", "lte"})
	plan := r.plan(req)
	req["confirmed"], req["state_hash"] = true, plan.StateHash
	job := decode[contract.Job](t, r.call("submit", req))
	r.gone("job " + job.ID)
	if seen := r.job(); seen.Done || seen.State != contract.JobRunning {
		t.Fatalf("%+v", seen)
	}
	if reply := r.call("submit", req); reply.OK || reply.Error.Code != "operation_running" {
		t.Fatalf("%+v", reply)
	}
	outcome(t, r.settled(), contract.JobInterrupted, contract.ResultFailed, "verified", true)
	r.writes("mode=lte", "mode=auto")
}

// The guard has gone too, as after a service stop, and the modem cannot be read yet.
func (r *rig) abandon(job contract.Job) {
	r.t.Helper()
	r.kill("guard " + job.ID)
	r.gone("guard " + job.ID)
	r.kill("job " + job.ID)
	r.gone("job " + job.ID)
	r.fault("read", "", sim.Unreadable)
}

func TestAnUnreadableModemHoldsTheReportBack(t *testing.T) {
	r := start(t, bands())
	r.fault("write", "nsa", sim.Hang)
	job := r.submit(request(nil, both...))
	r.reaches("Sending 2 of 2")
	r.abandon(job)
	seen := r.job()
	if seen.Done || seen.State != contract.JobInterrupted || seen.Result.Result != contract.ResultUnknown {
		t.Fatalf("%+v %+v", seen, seen.Result)
	}
	outcome(t, r.settled(), contract.JobInterrupted, contract.ResultFailed, "", false)
}

func TestAnUnresolvedChangeBlocksTheNext(t *testing.T) {
	r := start(t, bands())
	r.fault("write", "nsa", sim.Hang)
	req := request(nil, both...)
	plan := r.plan(req)
	req["confirmed"], req["state_hash"] = true, plan.StateHash
	job := decode[contract.Job](t, r.call("submit", req))
	r.reaches("Sending 2 of 2")
	r.abandon(job)
	if reply := r.call("submit", req); reply.OK || reply.Error.Code != "unresolved_operation" {
		t.Fatalf("%+v", reply)
	}
	if got := r.settled(); got.Result.Result != contract.ResultFailed {
		t.Fatalf("%+v", got.Result)
	}
	r.writes("sa=78")
}

func TestAnInterruptedChangeCanBeRestored(t *testing.T) {
	r := start(t, bands())
	r.fault("write", "nsa", sim.CrashBefore)
	r.submit(request(nil, both...))
	outcome(t, r.settled(), contract.JobInterrupted, contract.ResultFailed, "", false)
	restore := map[string]any{"kind": "restore_config"}
	plan := r.plan(restore)
	if len(plan.Changes) != 1 || plan.Changes[0].Key != "sa" || plan.Changes[0].To != "1,3" {
		t.Fatalf("%+v", plan)
	}
	restore["confirmed"], restore["state_hash"] = true, plan.StateHash
	decode[contract.Job](t, r.call("submit", restore))
	outcome(t, r.settled(), contract.JobFinished, contract.ResultVerified, "", false)
	r.settings(bands().Settings)
	r.writes("sa=78", "sa=1,3")
}

func TestAnUnreadableRecordIsSetAsideAndReported(t *testing.T) {
	r := start(t, bands())
	job := r.submit(request(nil, both...))
	r.settled()
	// A finished record becomes visible before its writer and guard release
	// their locks. Inject corruption only after both have actually exited:
	// Latest correctly refuses to repair a record still owned by a process.
	r.gone("job " + job.ID)
	r.gone("guard " + job.ID)
	found, _ := filepath.Glob(filepath.Join(r.dir, "journal", "*.json"))
	if len(found) != 1 {
		t.Fatal(found)
	}
	if err := os.WriteFile(found[0], []byte("{"), 0o600); err != nil {
		t.Fatal(err)
	}
	outcome(t, r.settled(), contract.JobInterrupted, contract.ResultUnknown, "", false)
	if _, err := os.Stat(found[0] + ".bad"); err != nil {
		t.Fatal(err)
	}
}

func TestRecordsAreKeptWithinALimit(t *testing.T) {
	r := start(t, bands())
	for i := 0; i < 11; i++ {
		r.submit(request(nil, []string{"mode", fmt.Sprint(i)}))
		r.settled()
	}
	// The job prunes just after its result becomes visible.
	deadline := time.Now().Add(10 * time.Second)
	for {
		found, _ := filepath.Glob(filepath.Join(r.dir, "journal", "*.json"))
		if len(found) == 8 {
			return
		}
		if time.Now().After(deadline) {
			t.Fatal(len(found))
		}
		time.Sleep(5 * time.Millisecond)
	}
}

func TestAJobRunsOnlyOnce(t *testing.T) {
	r := start(t, bands())
	job := r.submit(request(nil, []string{"sa", "78"}))
	r.settled()
	lock, err := os.Open(filepath.Join(r.dir, "journal", "operation.lock"))
	if err != nil {
		t.Fatal(err)
	}
	defer lock.Close()
	cmd := exec.Command(simBinary, "job", job.ID)
	cmd.ExtraFiles, cmd.Env = []*os.File{lock}, append(os.Environ(), "SC_SIM_DIR="+r.dir)
	if cmd.Run() == nil {
		t.Fatal("ran again")
	}
	r.writes("sa=78")
}

// A release contains no simulator, and until the enabled file names a type of change
// it can reach nothing that writes.
func TestAReleaseCarriesNoSimulator(t *testing.T) {
	raw, err := exec.Command("go", "list", "-deps", ".").Output()
	if err != nil {
		t.Fatal(err)
	}
	if strings.Contains(string(raw), "mc7510/sim") {
		t.Fatal("the simulator is in the release build")
	}
}
