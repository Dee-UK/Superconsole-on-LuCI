// Package sim is a simulated modem for testing the control path. Its state is on disk,
// so that it outlives the processes acting on it, and faults are queued in the same
// file. Releases never include it: only a build with the simmodem tag does.
package sim

import (
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"syscall"
	"time"

	"modemctl/control"
)

// Faults, each used once from the queue.
const (
	Refuse         = "refuse"          // write: no effect, definite refusal
	TimeoutLost    = "timeout_lost"    // write: no answer, no effect
	TimeoutApplied = "timeout_applied" // write: no answer, but it took effect
	TimeoutDark    = "timeout_dark"    // TimeoutApplied, and the modem stops answering reads for a while
	Stick          = "stick"           // write: accepted, no effect
	Lag            = "lag"             // write: takes effect two reads later
	Hang           = "hang"            // write: never returns
	Drop           = "drop"            // write: takes effect, and the connection is down while it holds
	DropForever    = "drop_forever"    // write: takes effect, and the connection stays down
	DropCrash      = "drop_crash"      // Drop, then the process dies
	CrashBefore    = "crash_before"    // write: the process dies before sending
	CrashAfter     = "crash_after"     // write: the process dies after it took effect
	Crash          = "crash"           // read or connected: the process dies
	Unreadable     = "unreadable"      // read: fails
)

// Fault waits in the queue for the first matching call.
type Fault struct {
	On  string `json:"on"` // write, read or connected
	Key string `json:"key,omitempty"`
	Do  string `json:"do"`
}

type pending struct {
	Key   string `json:"key"`
	Value string `json:"value"`
	Reads int    `json:"reads"`
}

// Modem is the simulated hardware's whole state.
type Modem struct {
	Settings  map[string]string `json:"settings"`
	Hidden    []string          `json:"hidden,omitempty"` // settings with no readback
	Down      bool              `json:"down,omitempty"`   // down for good
	Dark      int               `json:"dark,omitempty"`   // reads still to fail
	DownWhile map[string]string `json:"down_while,omitempty"`
	Pending   []pending         `json:"pending,omitempty"`
	Faults    []Fault           `json:"faults,omitempty"`
	Writes    []string          `json:"writes,omitempty"` // everything that reached the modem
}

// Device is the control.Device for one simulated modem.
type Device struct{ Dir string }

func (d Device) path() string { return filepath.Join(d.Dir, "modem.json") }

// Create writes a modem's starting state.
func Create(dir string, m Modem) error {
	return save(Device{dir}.path(), &m)
}

// Load reads the modem's current state.
func Load(dir string) (*Modem, error) {
	raw, err := os.ReadFile(Device{dir}.path())
	if err != nil {
		return nil, err
	}
	m := &Modem{}
	return m, json.Unmarshal(raw, m)
}

// Update changes the simulated modem, as another process or a person might.
func Update(dir string, change func(*Modem)) error { return Device{dir}.update(change) }

func save(path string, m *Modem) error {
	raw, err := json.Marshal(m)
	if err != nil {
		return err
	}
	if err := os.WriteFile(path+".new", raw, 0o600); err != nil {
		return err
	}
	return os.Rename(path+".new", path)
}

func (d Device) update(change func(*Modem)) error {
	lock, err := os.OpenFile(d.path()+".lock", os.O_CREATE|os.O_RDWR, 0o600)
	if err != nil {
		return err
	}
	defer lock.Close()
	if err := syscall.Flock(int(lock.Fd()), syscall.LOCK_EX); err != nil {
		return err
	}
	m, err := Load(d.Dir)
	if err != nil {
		return err
	}
	change(m)
	return save(d.path(), m)
}

func (m *Modem) take(on, key string) string {
	for i, f := range m.Faults {
		if f.On == on && (f.Key == "" || f.Key == key) {
			m.Faults = append(m.Faults[:i:i], m.Faults[i+1:]...)
			return f.Do
		}
	}
	return ""
}

func die() {
	syscall.Kill(syscall.Getpid(), syscall.SIGKILL)
	select {}
}

// Read returns every setting that has a readback.
func (d Device) Read() (control.State, error) {
	var do string
	state := control.State{}
	err := d.update(func(m *Modem) {
		if do = m.take("read", ""); do != "" {
			return
		}
		if m.Dark > 0 {
			m.Dark--
			do = Unreadable
			return
		}
		kept := m.Pending[:0]
		for _, p := range m.Pending {
			if p.Reads--; p.Reads <= 0 {
				m.Settings[p.Key] = p.Value
			} else {
				kept = append(kept, p)
			}
		}
		m.Pending = kept
		for k, v := range m.Settings {
			state[k] = v
		}
		for _, k := range m.Hidden {
			delete(state, k)
		}
	})
	switch {
	case err != nil:
		return nil, err
	case do == Crash:
		die()
	case do != "":
		return nil, errors.New("the simulated modem did not answer")
	}
	return state, nil
}

// Write sends one setting.
func (d Device) Write(key, value string) error {
	var do string
	err := d.update(func(m *Modem) {
		do = m.take("write", key)
		if do == CrashBefore || do == Hang {
			return
		}
		m.Writes = append(m.Writes, key+"="+value)
		switch do {
		case "", TimeoutApplied, CrashAfter:
			m.Settings[key] = value
		case TimeoutDark:
			m.Settings[key], m.Dark = value, 12
		case Lag:
			m.Pending = append(m.Pending, pending{key, value, 2})
		case Drop, DropCrash:
			m.Settings[key] = value
			if m.DownWhile == nil {
				m.DownWhile = map[string]string{}
			}
			m.DownWhile[key] = value
		case DropForever:
			m.Settings[key], m.Down = value, true
		}
	})
	if err != nil {
		return err
	}
	switch do {
	case Refuse:
		return fmt.Errorf("%w: %s", control.ErrRefused, key)
	case TimeoutLost, TimeoutApplied, TimeoutDark:
		return errors.New("the simulated modem did not answer")
	case Hang:
		time.Sleep(24 * time.Hour)
	case CrashBefore, CrashAfter, DropCrash:
		die()
	}
	return nil
}

// Connected reports whether the simulated connection is up.
func (d Device) Connected() (bool, error) {
	var do string
	up := true
	err := d.update(func(m *Modem) {
		do = m.take("connected", "")
		up = !m.Down
		for k, v := range m.DownWhile {
			if m.Settings[k] == v {
				up = false
			}
		}
	})
	if do == Crash {
		die()
	}
	return up, err
}
