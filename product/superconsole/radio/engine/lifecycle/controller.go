// Package lifecycle implements modem recovery policy inside the single radiod owner.
// Providers detect SIM/runtime state and fence chipset-specific recovery; this
// package never names a chipset, command, GPIO, service or device node.
package lifecycle

import (
	"context"
	"encoding/json"
	"errors"
	"os"
	"sync"
	"time"
)

// Observation is provider-internal. Token identifies the exact failed runtime,
// so a queued recovery cannot reset a newer instance or an administratively stopped one.
type Observation struct {
	Runtime     string `json:"runtime"` // ready | starting | stopped | fault | disabled | thermal | unknown
	SIM         string `json:"sim"`     // ready | absent | initializing | pin | puk | unknown
	Cause       string `json:"cause"`   // enum supplied by the provider, never raw modem output
	Recoverable bool   `json:"recoverable"`
	Token       string `json:"token,omitempty"`
}

// Provider reuses its existing supervisor/transport. Recover must independently
// recheck the token, administrative enablement and thermal inhibit before writing.
// An unsupported mechanism must not be advertised as recoverable.
type Provider interface {
	Observe(context.Context) (Observation, error)
	Recover(context.Context, Observation) error
}

// Status is a read-only snapshot, not permission to issue a reset.
type Status struct {
	Schema     int    `json:"schema"`
	State      string `json:"state"`
	Runtime    string `json:"runtime"`
	SIM        string `json:"sim"`
	Attempts   *int   `json:"attempts"`
	NextRetry  int64  `json:"next_retry_at,omitempty"`
	ObservedAt int64  `json:"observed_at"`
	Reason     string `json:"reason,omitempty"`
}

type budget struct {
	Schema   int   `json:"schema"`
	Attempts int   `json:"attempts"`
	Next     int64 `json:"next_retry_at"`
}

// Controller is owned by radiod. Tick runs on its mutation executor, never a
// second modem-control worker. Status readers may run concurrently.
type Controller struct {
	healthySince time.Time
	provider     Provider
	path         string
	budget       budget
	invalid      bool
	mu           sync.RWMutex
	status       Status
	Log          func(Status)
}

func New(p Provider, path string) *Controller {
	c := &Controller{provider: p, path: path, budget: budget{Schema: 1}, status: Status{Schema: 1, State: "unknown", Runtime: "unknown", SIM: "unknown"}}
	raw, err := os.ReadFile(path)
	if err == nil {
		if json.Unmarshal(raw, &c.budget) != nil || c.budget.Schema != 1 || c.budget.Attempts < 0 || c.budget.Attempts > 3 || c.budget.Next < 0 {
			c.invalid = true
		}
	} else if !os.IsNotExist(err) {
		c.invalid = true
	}
	return c
}
func (c *Controller) Status() Status { c.mu.RLock(); defer c.mu.RUnlock(); return c.status }
func sameAttempts(a, b *int) bool    { return a == nil && b == nil || a != nil && b != nil && *a == *b }
func attemptPointer(n int) *int      { return &n }
func (c *Controller) publish(s Status) {
	c.mu.Lock()
	old := c.status
	c.status = s
	c.mu.Unlock()
	if c.Log != nil && (old.State != s.State || old.Runtime != s.Runtime || old.SIM != s.SIM || old.Reason != s.Reason || !sameAttempts(old.Attempts, s.Attempts)) {
		c.Log(s)
	}
}
func (c *Controller) save() error { return atomicJSON(c.path, c.budget) }

func valid(o Observation) bool {
	switch o.Runtime {
	case "ready", "starting", "stopping", "stopped", "fault", "disabled", "thermal", "unknown":
	default:
		return false
	}
	switch o.SIM {
	case "ready", "absent", "initializing", "pin", "puk", "unknown":
	default:
		return false
	}
	for _, r := range o.Cause {
		if !(r >= 'a' && r <= 'z' || r >= '0' && r <= '9' || r == '_') {
			return false
		}
	}
	return len(o.Cause) <= 64 && (!o.Recoverable || (o.Runtime == "fault" || o.Runtime == "stopped") && o.Token != "")
}
func state(o Observation) string {
	if o.Runtime != "ready" {
		return o.Runtime
	}
	switch o.SIM {
	case "ready":
		return "ready"
	case "absent":
		return "sim_absent"
	case "pin", "puk":
		return "sim_locked"
	case "initializing":
		return "sim_initializing"
	}
	return "unknown"
}

// Tick permits at most three attempts, with 10/30/120 second backoff. The budget
// survives daemon restarts on tmpfs; ten minutes of observed runtime health resets
// it. SIM changes never reset a fault budget. Invalid/unwritable budget fails closed.
func (c *Controller) Tick(ctx context.Context, now time.Time) {
	tickStarted := time.Now()
	s := Status{Schema: 1, State: "unknown", Runtime: "unknown", SIM: "unknown", ObservedAt: now.Unix(), Attempts: nil}
	defer func() { c.publish(s) }()
	if ctx.Err() != nil {
		s.Reason = "owner_stopping"
		return
	}
	if !c.invalid {
		s.Attempts = attemptPointer(c.budget.Attempts)
	}
	observeCtx, cancel := context.WithTimeout(ctx, 20*time.Second)
	o, err := c.provider.Observe(observeCtx)
	cancel()
	if err != nil || !valid(o) {
		s.Reason = "observation_unavailable"
		return
	}
	observedNow := now.Add(time.Since(tickStarted))
	s.ObservedAt = observedNow.Unix()
	s.Runtime = o.Runtime
	s.SIM = o.SIM
	s.State = state(o)
	s.Reason = o.Cause
	if c.invalid {
		s.State = "blocked"
		s.Reason = "recovery_state_invalid"
		return
	}
	if o.Runtime == "ready" {
		if c.healthySince.IsZero() {
			c.healthySince = observedNow
			return
		}
		if observedNow.Sub(c.healthySince) >= 10*time.Minute && c.budget.Attempts != 0 {
			c.budget = budget{Schema: 1}
			if c.save() != nil {
				c.invalid = true
				s.State = "blocked"
				s.Reason = "recovery_state_unwritable"
				return
			}
			s.Attempts = attemptPointer(0)
		}
		return
	}
	// Only continuously observed health in this owner process resets a budget;
	// daemon downtime and wall-clock corrections must not count as healthy time.
	c.healthySince = time.Time{}
	if !o.Recoverable {
		return
	}
	if c.budget.Attempts >= 3 {
		s.State = "exhausted"
		s.Reason = "recovery_budget_exhausted"
		return
	}
	if now.Unix() < c.budget.Next {
		s.State = "backoff"
		s.NextRetry = c.budget.Next
		return
	}
	backoff := []time.Duration{10 * time.Second, 30 * time.Second, 120 * time.Second}[c.budget.Attempts]
	// Reserve the worst-case timeout before issuing any write. A daemon crash
	// during recovery must not erase the delay.
	c.budget.Next = now.Add(time.Since(tickStarted) + 120*time.Second + backoff).Unix()
	c.budget.Attempts++
	s.Attempts = attemptPointer(c.budget.Attempts)
	s.NextRetry = c.budget.Next
	if c.save() != nil {
		c.invalid = true
		s.State = "blocked"
		s.Reason = "recovery_state_unwritable"
		return
	}
	s.State = "recovering"
	if ctx.Err() != nil {
		s.State = "unknown"
		s.Reason = "owner_stopping"
		return
	}
	c.publish(s)
	recoverCtx, done := context.WithTimeout(ctx, 120*time.Second)
	err = c.provider.Recover(recoverCtx, o)
	done()
	c.budget.Next = now.Add(time.Since(tickStarted) + backoff).Unix()
	if c.save() != nil {
		c.invalid = true
		s.State = "blocked"
		s.Reason = "recovery_state_unwritable"
		return
	}
	s.NextRetry = c.budget.Next
	s.State = "backoff"
	if err != nil {
		s.Reason = "recovery_failed"
	} else {
		s.Reason = "awaiting_runtime"
	}
	// Only a subsequent observation can establish READY, never a successful command.
}

var ErrUnsupported = errors.New("provider recovery unsupported")

// RadioReadiness is optional: some SDKs return plausible but invalid values
// before firmware/runtime readiness. Other transports can remain usable while
// their data-session service is unavailable, so no universal data-ready gate is imposed.
type RadioReadiness interface{ ReadyForRadio() bool }
