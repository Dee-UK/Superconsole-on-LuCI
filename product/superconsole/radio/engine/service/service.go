// Package service is superconsole-radiod's authoritative modem service (ADR-0016). One
// process owns modem state: a single executor goroutine performs every state-changing
// operation, data session and radio alike, in order. Read-only queries are answered
// concurrently. netifd, rpcd and the CLI are clients of its Unix socket. Radio providers
// that are still one-shot CLIs (heritage contract; the ZTE adapter re-executes detached
// jobs) run as child processes of the executor, so no client drives a provider directly.
package service

import (
	"bufio"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"syscall"
	"time"

	"modemctl/antenna"
	"modemctl/lifecycle"
	"modemctl/session"
)

// Paths; tests override them.
var (
	Socket         = "/var/run/superconsole/radiod.sock"
	PidLock        = "/var/run/superconsole/radiod.lock"
	RecoveryBudget = "/var/run/superconsole/recovery.json"
	Sessions       = "/var/run/superconsole/sessions.json" // tmpfs: survives a daemon restart, not a reboot
	AntennaState   = "/var/run/superconsole/antenna.json"  // tmpfs: read by the indicator service
)

// ReadOnlyRadio are provider commands that never change modem state.
var ReadOnlyRadio = map[string]bool{"get_connection": true, "get_exploration": true, "status": true, "capabilities": true, "scenarios": true,
	"get_config": true, "get_locks": true, "get_antenna": true, "get_scan": true, "get_whitelist": true, "plan_config": true, "plan_whitelist": true, "get_job": true,
	"get_profiles": true, "get_activation": true, "get_roaming": true, "get_sim": true, "msg_status": true, "msg_list": true}

// These operations require live radio state; capability/planning/job history
// reads remain available during recovery. The provider decides readiness.
var LiveRadioRead = map[string]bool{"get_connection": true, "get_exploration": true, "status": true, "get_sim": true, "get_config": true, "get_locks": true, "get_antenna": true, "get_neighbours": true, "msg_status": true, "msg_list": true}

// Request is one client call.
type Request struct {
	Op   string          `json:"op"` // session.capabilities|session.ready|session.up|session.status|session.down|radio.run|antenna.*
	Args json.RawMessage `json:"args,omitempty"`
}

// Service is the single owner.
type Service struct {
	Name     string
	Backend  session.Backend
	Radio    func(args []string) ([]byte, int) // runs one provider command (child process)
	mu       sync.RWMutex                      // guards sessions for readers
	Life     *lifecycle.Controller
	Antenna  *antenna.Controller // nil without a motorised antenna
	sessions map[string]session.Session
	work     chan func()
}

type reply = map[string]any

func ok(v any) reply { return reply{"ok": true, "version": session.Version, "value": v} }
func fail(e *session.Error) reply {
	return reply{"ok": false, "version": session.Version, "error": e}
}

// New loads persisted sessions and reconciles them with the backend (restart recovery).
func New(name string, b session.Backend, radio func([]string) ([]byte, int)) *Service {
	s := &Service{Name: name, Backend: b, Radio: radio, sessions: map[string]session.Session{}, work: make(chan func())}
	if provider, supported := b.(lifecycle.Provider); supported {
		s.Life = lifecycle.New(provider, RecoveryBudget)
		s.Life.Log = func(h lifecycle.Status) {
			attempts := "unknown"
			if h.Attempts != nil {
				attempts = fmt.Sprint(*h.Attempts)
			}
			log.Printf("lifecycle state=%s runtime=%s sim=%s reason=%s attempts=%s", h.State, h.Runtime, h.SIM, h.Reason, attempts)
		}
	}
	var saved map[string]session.Session
	if raw, err := os.ReadFile(Sessions); err == nil && json.Unmarshal(raw, &saved) == nil {
		for id := range saved {
			if cur, e := b.Status(id); e == nil && cur.State == "connected" {
				s.sessions[id] = cur
			}
		}
	}
	s.persist()
	go func() {
		for f := range s.work {
			f()
		}
	}()
	return s
}

func (s *Service) persist() {
	raw, _ := json.Marshal(s.sessions)
	tmp := Sessions + ".tmp"
	if os.MkdirAll(filepath.Dir(Sessions), 0o700) == nil && os.WriteFile(tmp, raw, 0o600) == nil {
		_ = os.Rename(tmp, Sessions)
	}
}

// exclusive runs f on the executor and waits for its reply.
func (s *Service) exclusive(f func() reply) reply {
	done := make(chan reply, 1)
	s.work <- func() { done <- f() }
	return <-done
}

// Handle answers one request.
func (s *Service) Handle(r Request) reply {
	switch r.Op {
	case "lifecycle.status":
		if s.Life == nil {
			return fail(session.Errorf("unsupported", false, false, "provider has no lifecycle observation"))
		}
		return ok(s.Life.Status())
	case "antenna.status", "antenna.start", "antenna.stop", "antenna.toggle":
		return s.antennaCall(r.Op)
	case "session.capabilities":
		return ok(s.Backend.Capabilities())
	case "session.ready":
		return ok(s.Backend.Ready())
	case "session.status":
		var id string
		if json.Unmarshal(r.Args, &id) != nil {
			return fail(session.Errorf("invalid_argument", false, false, "status needs a session id"))
		}
		s.mu.RLock()
		stored, known := s.sessions[id]
		s.mu.RUnlock()
		if !known {
			return fail(session.Errorf("not_found", false, false, "no session %s", id))
		}
		if stored.State != "connected" {
			return ok(stored)
		}
		cur, e := s.Backend.Status(id)
		if e != nil {
			return fail(e)
		}
		return ok(cur)
	case "session.up":
		var q session.Request
		if err := json.Unmarshal(r.Args, &q); err != nil {
			return fail(session.Errorf("invalid_argument", false, true, "request: %v", err))
		}
		if e := q.Validate(s.Backend.Capabilities()); e != nil {
			return fail(e)
		}
		return s.exclusive(func() reply {
			cur, e := s.Backend.Up(q)
			if e != nil {
				return fail(e)
			}
			cur.Schema = session.Version
			if (q.Mode == session.ModePassthrough) != (cur.Mode == session.ModePassthrough) {
				if cur.ID != "" {
					_ = s.Backend.Down(cur.ID)
				}
				return fail(session.Errorf("unsupported", false, true, "backend returned a different session mode"))
			}
			if e := session.CheckSession(cur); e != nil {
				if cur.Mode == session.ModePassthrough && cur.ID != "" {
					_ = s.Backend.Down(cur.ID)
				}
				return fail(e)
			}
			s.mu.Lock()
			s.sessions[cur.ID] = cur
			s.persist()
			s.mu.Unlock()
			return ok(cur)
		})
	case "session.down":
		var id string
		if json.Unmarshal(r.Args, &id) != nil {
			return fail(session.Errorf("invalid_argument", false, false, "down needs a session id"))
		}
		return s.exclusive(func() reply {
			if e := s.Backend.Down(id); e != nil {
				return fail(e)
			}
			s.mu.Lock()
			delete(s.sessions, id)
			s.persist()
			s.mu.Unlock()
			return ok(reply{"schema": session.Version, "id": id, "state": "disconnected"})
		})
	case "radio.run":
		var args []string
		if json.Unmarshal(r.Args, &args) != nil || len(args) == 0 || s.Radio == nil {
			return fail(session.Errorf("invalid_argument", false, false, "radio.run needs provider arguments"))
		}
		run := func() reply {
			if gate, known := s.Backend.(lifecycle.RadioReadiness); known && LiveRadioRead[args[0]] && !gate.ReadyForRadio() {
				out, _ := json.Marshal(map[string]any{"ok": false, "version": 3, "error": map[string]any{"code": "temporarily_unavailable", "message": "Modem runtime is not ready; live radio state is unavailable.", "retryable": true}})
				return reply{"ok": false, "exit": 1, "output": json.RawMessage(out)}
			}
			out, rc := s.Radio(args)
			return reply{"ok": rc == 0, "exit": rc, "output": json.RawMessage(validJSON(out))}
		}
		if ReadOnlyRadio[args[0]] {
			return run()
		}
		return s.exclusive(run)
	}
	return fail(session.Errorf("invalid_argument", false, false, "unknown op %q", r.Op))
}

// UseAntenna gives the service the device's motorised antenna. A search only moves the
// antenna and reads the signal, so it runs beside the executor: a search of several minutes
// never delays a connection or modem recovery.
func (s *Service) UseAntenna(g antenna.Geometry, open func() (antenna.Motor, error)) {
	s.Antenna = antenna.New(g, open, func(context.Context) (antenna.Reading, error) {
		args, _ := json.Marshal([]string{"status", `{"fresh":true}`})
		out, _ := s.Handle(Request{Op: "radio.run", Args: args})["output"].(json.RawMessage)
		return antenna.ParseStatus(out)
	}, AntennaState)
}

func (s *Service) antennaCall(op string) reply {
	if s.Antenna == nil {
		return fail(session.Errorf("unsupported", false, false, "this device has no motorised antenna"))
	}
	if op == "antenna.stop" || op == "antenna.toggle" {
		if s.Antenna.Stop() || op == "antenna.stop" {
			return ok(s.Antenna.Status())
		}
	}
	if op == "antenna.start" || op == "antenna.toggle" {
		started, err := s.Antenna.Start()
		if errors.Is(err, antenna.ErrNoMotor) {
			return fail(session.Errorf("unsupported", false, false, "this kernel has no antenna motor driver"))
		}
		if err != nil {
			return fail(session.Errorf("antenna_unavailable", true, false, "%v", err))
		}
		if !started {
			return fail(session.Errorf("busy", true, false, "an antenna search is already running"))
		}
	}
	return ok(s.Antenna.Status())
}

func validJSON(b []byte) []byte {
	if json.Valid(b) {
		return b
	}
	q, _ := json.Marshal(string(b))
	return q
}

// Serve listens on Socket until the listener fails. A second instance is refused.
func (s *Service) Serve() error {
	if err := os.MkdirAll(filepath.Dir(Socket), 0o700); err != nil {
		return err
	}
	f, err := os.OpenFile(PidLock, os.O_CREATE|os.O_RDWR, 0o600)
	if err != nil {
		return err
	}
	defer f.Close()
	if syscall.Flock(int(f.Fd()), syscall.LOCK_EX|syscall.LOCK_NB) != nil {
		return errors.New("another superconsole-radiod service owns the modem")
	}
	_ = os.Remove(Socket)
	ln, err := net.Listen("unix", Socket)
	if err != nil {
		return err
	}
	defer ln.Close()
	_ = os.Chmod(Socket, 0o600)
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	if s.Life != nil {
		go s.watchLifecycle(ctx)
	}
	for {
		c, err := ln.Accept()
		if err != nil {
			return err
		}
		go func(c net.Conn) {
			defer c.Close()
			_ = c.SetDeadline(time.Now().Add(10 * time.Minute))
			var r Request
			if err := json.NewDecoder(bufio.NewReader(c)).Decode(&r); err != nil {
				_ = json.NewEncoder(c).Encode(fail(session.Errorf("invalid_argument", false, false, "request: %v", err)))
				return
			}
			_ = json.NewEncoder(c).Encode(s.Handle(r))
		}(c)
	}
}

// Call is the client side: one request, one reply. An absent service is owner_unavailable.
func Call(r Request) (map[string]any, error) {
	c, err := net.DialTimeout("unix", Socket, 2*time.Second)
	if err != nil {
		return reply{"ok": false, "version": session.Version,
			"error": session.Errorf("owner_unavailable", true, false, "superconsole-radiod service not running")}, nil
	}
	defer c.Close()
	// Read-only lease polling must not hang netifd or require an optional
	// external timeout utility. Keep long-running mutation/scan policy unchanged.
	if r.Op == "session.status" || r.Op == "lifecycle.status" || strings.HasPrefix(r.Op, "antenna.") {
		if err := c.SetDeadline(time.Now().Add(15 * time.Second)); err != nil {
			return nil, err
		}
	}
	if err := json.NewEncoder(c).Encode(r); err != nil {
		return nil, err
	}
	var out map[string]any
	err = json.NewDecoder(c).Decode(&out)
	return out, err
}

// ChildRadio runs `exe args...` as the provider process (stdout captured).
func ChildRadio(exe string) func([]string) ([]byte, int) {
	return func(args []string) ([]byte, int) {
		cmd := exec.Command(exe, args...)
		cmd.Env = append(os.Environ(), "SUPERCONSOLE_RADIOD_CHILD=1")
		out, err := cmd.Output()
		if ee, isExit := err.(*exec.ExitError); isExit {
			return out, ee.ExitCode()
		} else if err != nil {
			return []byte(err.Error()), 127
		}
		return out, 0
	}
}

// One periodic observer, started only after exclusive service ownership. Skip a
// busy executor instead of queuing resets behind scans or other mutations.
func (s *Service) watchLifecycle(ctx context.Context) {
	ticker := time.NewTicker(5 * time.Second)
	defer ticker.Stop()
	for {
		select {
		case <-ctx.Done():
			return
		case now := <-ticker.C:
			select {
			case s.work <- func() { s.Life.Tick(ctx, now); s.invalidateLostSessions() }:
			case <-ctx.Done():
				return
			default:
			}
		}
	}
}

// A confirmed SIM/runtime loss retires cached bearer observations. A later
// healthy modem does not resurrect pre-reset addresses; netifd must obtain a new
// activation through session.up. Transient unknown telemetry does not retire it.
func (s *Service) invalidateLostSessions() {
	h := s.Life.Status()
	lost := h.Runtime == "stopping" || h.Runtime == "stopped" || h.Runtime == "fault" || h.Runtime == "disabled" || h.Runtime == "thermal" || h.SIM == "absent" || h.SIM == "pin" || h.SIM == "puk"
	if !lost {
		return
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	changed := false
	for id, cur := range s.sessions {
		if cur.State == "connected" {
			cur.State = "disconnected"
			cur.IPv4 = nil
			cur.IPv6 = nil
			cur.Handoff = nil
			cur.DNS = nil
			s.sessions[id] = cur
			changed = true
		}
	}
	if changed {
		s.persist()
	}
}
