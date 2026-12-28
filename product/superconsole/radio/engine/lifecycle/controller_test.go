package lifecycle

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"testing"
	"time"
)

type device struct {
	obs           Observation
	reads, resets int
	err           error
	recoverErr    error
}

func (d *device) Observe(context.Context) (Observation, error) { d.reads++; return d.obs, d.err }
func (d *device) Recover(_ context.Context, o Observation) error {
	d.resets++
	if o.Token != d.obs.Token {
		return errors.New("stale runtime")
	}
	return d.recoverErr
}
func fault() Observation {
	return Observation{Runtime: "fault", SIM: "unknown", Cause: "modem_assertion", Recoverable: true, Token: "generation-1"}
}
func TestSIMHotplugNeverResetsModem(t *testing.T) {
	d := &device{}
	c := New(d, filepath.Join(t.TempDir(), "budget.json"))
	now := time.Unix(1000, 0)
	for _, sim := range []string{"absent", "initializing", "ready", "absent", "ready", "pin", "puk"} {
		d.obs = Observation{Runtime: "ready", SIM: sim}
		c.Tick(context.Background(), now)
		now = now.Add(time.Second)
		if c.Status().SIM != sim || d.resets != 0 {
			t.Fatalf("SIM %s: %+v resets=%d", sim, c.Status(), d.resets)
		}
	}
}
func TestBudgetSurvivesDaemonRestartAndSIMChange(t *testing.T) {
	path := filepath.Join(t.TempDir(), "budget.json")
	d := &device{obs: fault(), recoverErr: errors.New("reset failed")}
	now := time.Unix(1000, 0)
	for attempt := 1; attempt <= 3; attempt++ {
		c := New(d, path)
		c.Tick(context.Background(), now)
		if d.resets != attempt || (c.Status().Attempts == nil || *c.Status().Attempts != attempt) || c.Status().State != "backoff" {
			t.Fatalf("%+v resets=%d", c.Status(), d.resets)
		}
		c.Tick(context.Background(), now)
		if d.resets != attempt {
			t.Fatal("backoff bypassed")
		}
		d.obs.SIM = "absent"
		c = New(d, path)
		c.Tick(context.Background(), now)
		if d.resets != attempt {
			t.Fatal("SIM bypassed budget")
		}
		now = now.Add(300 * time.Second)
	}
	c := New(d, path)
	c.Tick(context.Background(), now)
	if d.resets != 3 || c.Status().State != "exhausted" {
		t.Fatalf("%+v", c.Status())
	}
	d.obs = Observation{Runtime: "ready", SIM: "ready"}
	c.Tick(context.Background(), now)
	c.Tick(context.Background(), now.Add(601*time.Second))
	if c.Status().Attempts == nil || *c.Status().Attempts != 0 {
		t.Fatal("stable runtime failed to reset budget")
	}
}
func TestNoResetWithoutSupportedConfirmedFailure(t *testing.T) {
	for _, runtime := range []string{"starting", "stopping", "unknown", "disabled", "thermal", "stopped", "ready"} {
		d := &device{obs: Observation{Runtime: runtime, SIM: "unknown"}}
		c := New(d, filepath.Join(t.TempDir(), "state"))
		c.Tick(context.Background(), time.Unix(1000, 0))
		if d.resets != 0 {
			t.Fatal("unsupported state reset", runtime)
		}
	}
	d := &device{obs: fault(), err: errors.New("transport down")}
	c := New(d, filepath.Join(t.TempDir(), "state"))
	c.Tick(context.Background(), time.Unix(1000, 0))
	if d.resets != 0 || c.Status().State != "unknown" {
		t.Fatal("observation failure reset modem")
	}
}
func TestInvalidOrUnwritableBudgetCannotRecover(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "state")
	os.WriteFile(path, []byte(`{"schema":1,"attempts":-1}`), 0600)
	d := &device{obs: fault()}
	c := New(d, path)
	c.Tick(context.Background(), time.Unix(1000, 0))
	if d.resets != 0 || c.Status().State != "blocked" || c.Status().Attempts != nil {
		t.Fatal("invalid budget reset modem or fabricated a count")
	}
	c = New(d, filepath.Join(path, "unwritable"))
	c.Tick(context.Background(), time.Unix(1000, 0))
	if d.resets != 0 || c.Status().State != "blocked" {
		t.Fatal("unpreserved attempt reset modem")
	}
}
func TestCommandSuccessDoesNotClaimRuntimeReady(t *testing.T) {
	d := &device{obs: fault()}
	c := New(d, filepath.Join(t.TempDir(), "state"))
	c.Tick(context.Background(), time.Unix(1000, 0))
	if c.Status().State == "ready" || c.Status().Reason != "awaiting_runtime" {
		t.Fatalf("%+v", c.Status())
	}
	d.obs = Observation{Runtime: "ready", SIM: "absent"}
	c.Tick(context.Background(), time.Unix(1001, 0))
	if c.Status().State != "sim_absent" {
		t.Fatalf("%+v", c.Status())
	}
}

func TestStoppedOwnerCannotStartRecovery(t *testing.T) {
	d := &device{obs: fault()}
	c := New(d, filepath.Join(t.TempDir(), "budget"))
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	c.Tick(ctx, time.Now())
	if d.reads != 0 || d.resets != 0 {
		t.Fatal("stopped owner touched the provider")
	}
}
