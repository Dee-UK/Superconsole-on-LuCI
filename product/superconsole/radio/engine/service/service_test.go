package service

import (
	"context"
	"encoding/json"
	"net"
	"os"
	"path/filepath"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"modemctl/antenna"
	"modemctl/lifecycle"
	"modemctl/session"
	"modemctl/session/simsession"
)

func setup(t *testing.T) {
	// Unix sockets have a short pathname limit, including macOS's long TMPDIR.
	d, err := os.MkdirTemp("", "sc-service-")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = os.RemoveAll(d) })
	Socket, PidLock, Sessions = filepath.Join(d, "s.sock"), filepath.Join(d, "lock"), filepath.Join(d, "sessions.json")
	RecoveryBudget = filepath.Join(d, "recovery.json")
}

// slow wraps the simulator and records overlapping state changes.
type slow struct {
	simsession.Backend
	active, overlap int32
}

func (b *slow) Up(r session.Request) (session.Session, *session.Error) {
	if atomic.AddInt32(&b.active, 1) > 1 {
		atomic.StoreInt32(&b.overlap, 1)
	}
	time.Sleep(30 * time.Millisecond)
	atomic.AddInt32(&b.active, -1)
	return b.Backend.Up(r)
}

func req(op string, args any) Request {
	raw, _ := json.Marshal(args)
	return Request{Op: op, Args: raw}
}

func TestSessionLifecycleOverSocket(t *testing.T) {
	setup(t)
	s := New("simulator", &simsession.Backend{}, nil)
	go s.Serve()
	for i := 0; i < 50; i++ {
		if _, err := os.Stat(Socket); err == nil {
			break
		}
		time.Sleep(10 * time.Millisecond)
	}
	out, err := Call(Request{Op: "session.up", Args: json.RawMessage(`{"schema":1,"auth":{"method":"none"}}`)})
	if err != nil || out["ok"] != true {
		t.Fatalf("up: %v %v", out, err)
	}
	if out, _ = Call(req("session.status", "sim:1")); out["ok"] != true {
		t.Fatalf("status: %v", out)
	}
	if out, _ = Call(req("session.down", "sim:1")); out["ok"] != true {
		t.Fatalf("down: %v", out)
	}
	if out, _ = Call(req("session.status", "sim:1")); out["ok"] == true {
		t.Fatal("status of a released session succeeded")
	}
	// A second owner is refused while the first holds the modem.
	if err := New("simulator", &simsession.Backend{}, nil).Serve(); err == nil {
		t.Fatal("second service started")
	}
}

func TestOwnerUnavailable(t *testing.T) {
	setup(t)
	out, _ := Call(Request{Op: "session.ready"})
	if out["ok"] != false || out["error"].(*session.Error).Code != "owner_unavailable" {
		t.Fatalf("%v", out)
	}
}

func TestStateChangesSerialisedReadsConcurrent(t *testing.T) {
	setup(t)
	b := &slow{}
	var radioActive, radioOverlap int32
	radio := func(args []string) ([]byte, int) {
		if args[0] != "status" {
			if atomic.AddInt32(&radioActive, 1) > 1 {
				atomic.StoreInt32(&radioOverlap, 1)
			}
			time.Sleep(20 * time.Millisecond)
			atomic.AddInt32(&radioActive, -1)
		}
		return []byte(`{"ok":true}`), 0
	}
	s := New("simulator", b, radio)
	var wg sync.WaitGroup
	for i := 0; i < 4; i++ {
		wg.Add(2)
		go func() {
			defer wg.Done()
			s.Handle(Request{Op: "session.up", Args: json.RawMessage(`{"schema":1,"auth":{"method":"none"}}`)})
		}()
		go func() { defer wg.Done(); s.Handle(req("radio.run", []string{"cell-lock", "set"})) }()
	}
	start := time.Now()
	if r := s.Handle(req("radio.run", []string{"status"})); r["ok"] != true {
		t.Fatalf("read-only radio: %v", r)
	}
	if time.Since(start) > 15*time.Millisecond {
		t.Fatal("read-only call waited for the executor")
	}
	wg.Wait()
	if b.overlap != 0 || radioOverlap != 0 {
		t.Fatal("state-changing operations overlapped")
	}
}

func TestRestartRecovery(t *testing.T) {
	setup(t)
	s := New("simulator", &simsession.Backend{}, nil)
	if r := s.Handle(Request{Op: "session.up", Args: json.RawMessage(`{"schema":1,"auth":{"method":"none"}}`)}); r["ok"] != true {
		t.Fatal(r)
	}
	// A stale record for a session the backend no longer has is dropped on restart.
	raw, _ := os.ReadFile(Sessions)
	var m map[string]session.Session
	json.Unmarshal(raw, &m)
	m["sim:9"] = session.Session{ID: "sim:9", State: "connected"}
	raw, _ = json.Marshal(m)
	os.WriteFile(Sessions, raw, 0o600)
	s2 := New("simulator", &simsession.Backend{}, nil)
	if _, ok := s2.sessions["sim:1"]; !ok {
		t.Fatal("live session not recovered")
	}
	if _, ok := s2.sessions["sim:9"]; ok {
		t.Fatal("stale session recovered")
	}
}

// Exercise the production status deadline against an owner accepting the request
// but never replying. No external timeout program or modem is involved.
func TestHangingSessionStatusHasDeadline(t *testing.T) {
	setup(t)
	ln, err := net.Listen("unix", Socket)
	if err != nil {
		t.Fatal(err)
	}
	defer ln.Close()
	release := make(chan struct{})
	defer close(release)
	go func() {
		c, err := ln.Accept()
		if err != nil {
			return
		}
		defer c.Close()
		var r Request
		_ = json.NewDecoder(c).Decode(&r)
		<-release
	}()
	_, err = Call(req("session.status", "sim:1"))
	ne, ok := err.(net.Error)
	if !ok || !ne.Timeout() {
		t.Fatalf("hung status did not time out: %v", err)
	}
}

type lifecycleBackend struct {
	simsession.Backend
	observation lifecycle.Observation
	entered     chan struct{}
	release     chan struct{}
}

func (b *lifecycleBackend) Observe(context.Context) (lifecycle.Observation, error) {
	return b.observation, nil
}
func (b *lifecycleBackend) Recover(context.Context, lifecycle.Observation) error {
	close(b.entered)
	<-b.release
	return nil
}

func TestLifecycleSharesExecutorAndDoesNotResurrectCachedSession(t *testing.T) {
	setup(t)
	b := &lifecycleBackend{observation: lifecycle.Observation{Runtime: "fault", SIM: "unknown", Cause: "assertion", Recoverable: true, Token: "failed-instance"}, entered: make(chan struct{}), release: make(chan struct{})}
	s := New("simulator", b, nil)
	recovered := make(chan struct{})
	go func() {
		s.exclusive(func() reply { s.Life.Tick(context.Background(), time.Now()); return ok(nil) })
		close(recovered)
	}()
	<-b.entered
	if h := s.Handle(Request{Op: "lifecycle.status"})["value"].(lifecycle.Status); h.State != "recovering" {
		t.Fatalf("%+v", h)
	}
	up := make(chan reply, 1)
	go func() {
		up <- s.Handle(Request{Op: "session.up", Args: json.RawMessage(`{"schema":1,"auth":{"method":"none"}}`)})
	}()
	select {
	case <-up:
		t.Fatal("activation overlapped recovery")
	case <-time.After(20 * time.Millisecond):
	}
	close(b.release)
	<-recovered
	if out := <-up; out["ok"] != true {
		t.Fatalf("%v", out)
	}
	b.observation = lifecycle.Observation{Runtime: "ready", SIM: "absent"}
	s.exclusive(func() reply {
		s.Life.Tick(context.Background(), time.Now())
		s.invalidateLostSessions()
		return ok(nil)
	})
	if out := s.Handle(req("session.status", "sim:1")); out["ok"] != true || out["value"].(session.Session).State != "disconnected" {
		t.Fatalf("old connected bearer survived SIM loss: %v", out)
	}
	b.observation = lifecycle.Observation{Runtime: "ready", SIM: "ready"}
	s.exclusive(func() reply { s.Life.Tick(context.Background(), time.Now()); return ok(nil) })
	if out := s.Handle(req("session.status", "sim:1")); out["value"].(session.Session).State != "disconnected" {
		t.Fatal("healthy runtime resurrected old address")
	}
	if out := s.Handle(Request{Op: "session.up", Args: json.RawMessage(`{"schema":1,"auth":{"method":"none"}}`)}); out["ok"] != true {
		t.Fatal(out)
	}
}

type gatedSDK struct {
	simsession.Backend
	ready bool
}

func (b *gatedSDK) ReadyForRadio() bool { return b.ready }
func TestUnreadySDKCannotFabricateRadioOrSIMStatus(t *testing.T) {
	setup(t)
	b := &gatedSDK{}
	calls := 0
	s := New("simulator", b, func([]string) ([]byte, int) { calls++; return []byte(`{"ok":true}`), 0 })
	for _, cmd := range []string{"status", "get_sim", "get_config"} {
		if out := s.Handle(req("radio.run", []string{cmd})); out["ok"] != false {
			t.Fatal("unready SDK was queried", cmd)
		}
	}
	if calls != 0 {
		t.Fatal("invalid pre-readiness SDK output escaped")
	}
	if out := s.Handle(req("radio.run", []string{"capabilities"})); out["ok"] != true || calls != 1 {
		t.Fatal("offline capability read was suppressed")
	}
	b.ready = true
	if out := s.Handle(req("radio.run", []string{"status"})); out["ok"] != true || calls != 2 {
		t.Fatal("ready SDK stayed blocked")
	}
}

type still struct{ moves atomic.Int32 }

func (m *still) Move(ctx context.Context, steps int) error {
	m.moves.Add(1)
	<-ctx.Done()
	return ctx.Err()
}
func (m *still) Close() error { return nil }

// The search runs beside the executor: connections keep working during it, one request
// toggles it, and its readings are always asked for fresh.
func TestAntennaSearch(t *testing.T) {
	setup(t)
	AntennaState = filepath.Join(filepath.Dir(Socket), "antenna.json")
	var stale atomic.Int32
	s := New("simulator", &simsession.Backend{}, func(args []string) ([]byte, int) {
		if len(args) != 2 || args[0] != "status" || args[1] != `{"fresh":true}` {
			stale.Add(1)
		}
		return []byte(`{"ok":true,"value":{"connection":"registered","serving":[{"rat":"NR","band":"N78","channel":640000,"pci":9,"rsrp":-90,"sinr":10}]}}`), 0
	})
	if out := s.Handle(Request{Op: "antenna.start"}); out["ok"] != false {
		t.Fatal("started without a motor", out)
	}
	m := &still{}
	s.UseAntenna(antenna.Geometry{StepsPerDegree: 71, WindBack: 300, Sweep: 270}, func() (antenna.Motor, error) { return m, nil })
	s.Antenna.Settle, s.Antenna.Gap = time.Millisecond, time.Millisecond
	if out := s.Handle(Request{Op: "antenna.toggle"}); out["ok"] != true {
		t.Fatal(out)
	}
	for i := 0; i < 200 && m.moves.Load() == 0; i++ {
		time.Sleep(5 * time.Millisecond)
	}
	if m.moves.Load() != 1 || stale.Load() != 0 {
		t.Fatalf("moves %d, cached reads %d", m.moves.Load(), stale.Load())
	}
	if out := s.Handle(Request{Op: "antenna.start"}); out["ok"] != false {
		t.Fatal("second search started", out)
	}
	if out := s.Handle(req("session.up", map[string]any{"schema": 1, "auth": map[string]any{"method": "none"}})); out["ok"] != true {
		t.Fatal("a search blocked the connection", out)
	}
	s.Handle(Request{Op: "antenna.toggle"})
	for i := 0; i < 200 && s.Antenna.Status().State == "running"; i++ {
		time.Sleep(5 * time.Millisecond)
	}
	if st := s.Antenna.Status(); st.Outcome != "stopped" {
		t.Fatalf("%+v", st)
	}
}
