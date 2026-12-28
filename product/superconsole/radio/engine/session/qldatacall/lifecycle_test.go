package qldatacall

import (
	"context"
	"errors"
	"modemctl/lifecycle"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func recoveryBackend(t *testing.T) *Backend {
	t.Helper()
	b := backend(t, &fake{sim: []string{"QL_SIM_STATUS_COMPLETE_READY"}})
	dir := t.TempDir()
	pids := filepath.Join(dir, "pid")
	os.Mkdir(pids, 0700)
	b.ProcRoot = filepath.Join(dir, "proc")
	os.Mkdir(b.ProcRoot, 0700)
	b.Decl.Lifecycle = &RuntimeControl{Schema: 1, Driver: "mt6890-ccci-v1", StateFile: filepath.Join(dir, "phase"), PIDDir: pids, Service: "/etc/init.d/runtime-test"}
	os.Remove(b.Decl.ReadyFile)
	os.WriteFile(b.Decl.CCCIBoot, []byte("md1:1 | md2:n/a\n"), 0600)
	if e := lifecycle.WritePhase(b.Decl.Lifecycle.StateFile, "fault", "supervisor_exit"); e != nil {
		t.Fatal(e)
	}
	return b
}
func TestOnlyNativeColdOrGatedWithoutOwnersMayRestart(t *testing.T) {
	for _, state := range []string{"0", "1", "2", "3", "4", "5", "6", "7", "10", "unknown"} {
		b := recoveryBackend(t)
		os.WriteFile(b.Decl.CCCIBoot, []byte("md1:"+state+" | md2:n/a"), 0600)
		o, e := b.Observe(context.Background())
		want := state == "0" || state == "1"
		if e != nil || o.Recoverable != want {
			t.Fatalf("%s: %+v %v", state, o, e)
		}
	}
	b := recoveryBackend(t)
	os.WriteFile(filepath.Join(b.Decl.Lifecycle.PIDDir, "ccci_mdinit"), []byte("123"), 0600)
	os.Mkdir(filepath.Join(b.ProcRoot, "123"), 0700)
	os.WriteFile(filepath.Join(b.ProcRoot, "123", "comm"), []byte("ccci_mdinit\n"), 0600)
	o, _ := b.Observe(context.Background())
	if o.Recoverable {
		t.Fatal("competing owner allowed")
	}
}
func TestQueuedRestartFencesAdministrativeStopAndNewGeneration(t *testing.T) {
	for _, transition := range []string{"disabled", "fault"} {
		b := recoveryBackend(t)
		old, _ := b.Observe(context.Background())
		called := false
		b.ControlExec = func(context.Context, string, ...string) error { called = true; return nil }
		lifecycle.WritePhase(b.Decl.Lifecycle.StateFile, transition, "new_generation")
		if e := b.Recover(context.Background(), old); e == nil || called {
			t.Fatal("stale recovery ran", transition)
		}
	}
	b := recoveryBackend(t)
	o, _ := b.Observe(context.Background())
	called := false
	b.ControlExec = func(_ context.Context, name string, args ...string) error {
		called = true
		if name != "/etc/init.d/runtime-test" || strings.Join(args, " ") != "restart" {
			t.Fatal("unexpected action", name, args)
		}
		return nil
	}
	if e := b.Recover(context.Background(), o); e != nil || !called {
		t.Fatalf("%v %t", e, called)
	}
}
func TestThermalAndUnknownObservationNeverReset(t *testing.T) {
	b := recoveryBackend(t)
	os.WriteFile(b.Decl.ThermalStopFile, nil, 0600)
	o, _ := b.Observe(context.Background())
	if o.Recoverable || o.Runtime != "thermal" {
		t.Fatalf("%+v", o)
	}
	b = backend(t, &fake{sim: []string{"QL_SIM_STATUS_NOT_INSERT"}})
	b.Exec = func(string, ...string) (string, error) {
		return "QL_SIM_STATUS_NOT_INSERT", errors.New("transport down")
	}
	o, e := b.Observe(context.Background())
	if e == nil || o.SIM != "unknown" || o.Recoverable {
		t.Fatalf("transport inferred absence: %+v %v", o, e)
	}
}

func TestRuntimeTransitionCannotProduceFalsePUK(t *testing.T) {
	b := backend(t, &fake{})
	b.Exec = func(string, ...string) (string, error) {
		os.WriteFile(b.Decl.CCCIBoot, []byte("md1:5\n"), 0600)
		return "QL_SIM_STATUS_SIM_PUK", nil
	}
	o, e := b.Observe(context.Background())
	if e == nil || o.SIM != "unknown" {
		t.Fatalf("unstable SDK result escaped: %+v %v", o, e)
	}
}
