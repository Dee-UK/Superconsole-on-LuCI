package t830

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"syscall"
	"testing"
	"time"
)

type fakeModem struct {
	slot  string
	calls []string
	fail  bool
	stick bool // set-sim-slot reports success but the readback keeps the old slot
}

func (m *fakeModem) control() *simControl {
	return &simControl{slots: []string{"1", "2"}, run: func(_ context.Context, op, arg string) (string, error) {
		m.calls = append(m.calls, op+" "+arg)
		if m.fail {
			return "", errors.New("adapter failed")
		}
		if op == "set-sim-slot" && !m.stick {
			m.slot = arg
		}
		return m.slot, nil
	}}
}

func runOne(t *testing.T, sim *simControl, args ...string) response {
	t.Helper()
	var out bytes.Buffer
	if Run(args, &out, nil, func() *simControl { return sim }, func() *Changes { return nil }, func() controller { return nil }) != 0 {
		t.Fatal("nonzero exit")
	}
	var r response
	if err := json.Unmarshal(out.Bytes(), &r); err != nil {
		t.Fatal(err)
	}
	return r
}

func TestSIMSlotCapability(t *testing.T) {
	caps := capabilities((&fakeModem{slot: "1"}).control(), false, false).(map[string]any)["features"].(map[string]feature)
	f, ok := caps["sim.slot"]
	if !ok || f.State != "supported" || len(f.Slots) != 2 || f.Readback == nil || !*f.Readback || f.Write != "classified" {
		t.Fatalf("sim.slot = %+v", f)
	}
	if _, ok := capabilities(nil, false, false).(map[string]any)["features"].(map[string]feature)["sim.slot"]; ok {
		t.Fatal("sim.slot advertised without a control adapter")
	}
}

func TestGetAndSetSIMSlot(t *testing.T) {
	m := &fakeModem{slot: "1"}
	r := runOne(t, m.control(), "get_sim")
	if !r.OK || r.Value.(map[string]any)["slot"].(map[string]any)["active"] != "1" {
		t.Fatalf("get_sim = %+v", r)
	}
	r = runOne(t, m.control(), "set_sim_slot", `{"slot":"2","confirmed":true}`)
	if !r.OK || r.Value.(map[string]any)["outcome"] != "verified" || m.slot != "2" {
		t.Fatalf("set = %+v slot %s", r, m.slot)
	}
}

func TestSetSIMSlotRefusals(t *testing.T) {
	for name, tc := range map[string]struct {
		arg  string
		code string
		m    fakeModem
	}{
		"unconfirmed":   {`{"slot":"2"}`, "confirmation_required", fakeModem{slot: "1"}},
		"unknown slot":  {`{"slot":"3","confirmed":true}`, "invalid_request", fakeModem{slot: "1"}},
		"injected text": {`{"slot":"2;AT+CFUN=0","confirmed":true}`, "invalid_request", fakeModem{slot: "1"}},
		"extra field":   {`{"slot":"2","confirmed":true,"command":"AT"}`, "invalid_request", fakeModem{slot: "1"}},
		"not json":      {`2`, "invalid_request", fakeModem{slot: "1"}},
		"adapter fails": {`{"slot":"2","confirmed":true}`, "not_verified", fakeModem{slot: "1", fail: true}},
		"no readback":   {`{"slot":"2","confirmed":true}`, "not_verified", fakeModem{slot: "1", stick: true}},
	} {
		m := tc.m
		r := runOne(t, m.control(), "set_sim_slot", tc.arg)
		if r.OK || r.Error == nil || r.Error.Code != tc.code {
			t.Errorf("%s: %+v", name, r)
		}
		if (tc.code == "invalid_request" || tc.code == "confirmation_required") && len(m.calls) != 0 {
			t.Errorf("%s: adapter called %v", name, m.calls)
		}
	}
	if r := runOne(t, nil, "set_sim_slot", `{"slot":"2","confirmed":true}`); r.OK || r.Error.Code != "unsupported" {
		t.Fatalf("absent control: %+v", r)
	}
}

func TestControlDeclaration(t *testing.T) {
	dir := t.TempDir()
	adapter := filepath.Join(dir, "radio-control")
	if err := os.WriteFile(adapter, []byte("#!/bin/sh\n"), 0o755); err != nil {
		t.Fatal(err)
	}
	write := func(body string) string {
		p := filepath.Join(dir, "t830-control.json")
		if err := os.WriteFile(p, []byte(body), 0o644); err != nil {
			t.Fatal(err)
		}
		return p
	}
	if platformSIM(write(`{"schema":1,"control":"`+adapter+`","sim_slots":["1","2"]}`)) == nil {
		t.Fatal("valid declaration rejected")
	}
	for _, bad := range []string{
		`{"schema":2,"control":"` + adapter + `","sim_slots":["1","2"]}`,
		`{"schema":1,"control":"relative","sim_slots":["1","2"]}`,
		`{"schema":1,"control":"` + adapter + `","sim_slots":["1","1"]}`,
		`{"schema":1,"control":"` + adapter + `","sim_slots":["1","3"]}`,
		`{"schema":1,"control":"` + adapter + `","sim_slots":["1"]}`,
		`{"schema":1,"control":"` + adapter + `","sim_slots":["1","2"],"extra":1}`,
	} {
		if platformSIM(write(bad)) != nil {
			t.Errorf("accepted %s", bad)
		}
	}
	if err := os.Chmod(adapter, 0o775); err != nil {
		t.Fatal(err)
	}
	if platformSIM(write(`{"schema":1,"control":"`+adapter+`","sim_slots":["1","2"]}`)) != nil {
		t.Fatal("group-writable adapter accepted")
	}
}

// Observed on hardware (8 Dec): an adapter killed on timeout left its port reader running,
// holding the control lock. A timeout must end the adapter's whole process group.
func TestControllerTimeoutEndsProcessGroup(t *testing.T) {
	if runtime.GOOS != "linux" {
		t.Skip("Linux /proc process lifetime check; run the same Go test on the existing Linux runner")
	}
	dir := t.TempDir()
	pidFile := filepath.Join(dir, "child.pid")
	script := filepath.Join(dir, "control")
	body := "#!/bin/sh\nsleep 30 &\necho $! > " + pidFile + "\nwait\n"
	if err := os.WriteFile(script, []byte(body), 0o700); err != nil {
		t.Fatal(err)
	}
	run := platformController(controlDeclaration{Schema: 1, Control: script})
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	done := make(chan error, 1)
	go func() { _, err := run(ctx, "state", ""); done <- err }()
	var raw []byte
	for deadline := time.Now().Add(5 * time.Second); ; time.Sleep(5 * time.Millisecond) {
		var err error
		raw, err = os.ReadFile(pidFile)
		if err == nil && len(raw) > 0 {
			break
		}
		if time.Now().After(deadline) {
			t.Fatal("adapter did not start its child")
		}
	}
	cancel()
	select {
	case err := <-done:
		if err == nil {
			t.Fatal("cancelled adapter succeeded")
		}
	case <-time.After(2 * time.Second):
		t.Fatal("adapter did not exit after cancellation")
	}
	pid, _ := strconv.Atoi(strings.TrimSpace(string(raw)))
	time.Sleep(200 * time.Millisecond)
	// A killed child may linger as a zombie until it is reaped; only a live one counts.
	stat, err := os.ReadFile("/proc/" + strconv.Itoa(pid) + "/stat")
	alive := err == nil && !strings.Contains(string(stat), ") Z ")
	if pid > 0 && alive {
		_ = syscall.Kill(pid, syscall.SIGKILL)
		t.Fatal("the adapter's child survived the timeout")
	}
}
