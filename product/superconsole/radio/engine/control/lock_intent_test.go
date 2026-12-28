package control

import (
	"testing"
	"time"

	"modemctl/contract"
)

type disconnectedModem struct {
	state  State
	writes int
}

func (m *disconnectedModem) Read() (State, error)     { return m.state, nil }
func (m *disconnectedModem) Connected() (bool, error) { return false, nil }
func (m *disconnectedModem) Write(key, value string) error {
	m.state[key] = value
	m.writes++
	return nil
}

func TestIntentionalLockSurvivesDisconnectedApplyAndGuard(t *testing.T) {
	for _, guarded := range []bool{false, true} {
		m := &disconnectedModem{state: State{"lock": "old"}}
		e := &Engine{Store: Store{Dir: t.TempDir()}, Device: m, Tick: time.Nanosecond}
		if err := e.Store.prepare(); err != nil {
			t.Fatal(err)
		}
		entry := &Entry{Schema: schema, ID: "20261210T120000.000000000-00000001", Phase: phaseWriting, Prior: State{"lock": "old"}, Operation: Operation{
			Kind: "cells", Disrupts: true, PreserveOnDisconnect: true, Unproven: Acknowledge, Polls: 1,
			Changes: []contract.Change{{Key: "lock", From: "old", To: "requested"}},
		}}
		if !guarded {
			out := e.apply(entry)
			if out.Result != contract.ResultAcknowledged || out.Recovery != "unverified" {
				t.Fatalf("%+v", out)
			}
		} else {
			m.state["lock"] = "requested"
			if err := e.Store.save(entry); err != nil {
				t.Fatal(err)
			}
			lock, free, err := e.Store.take(guardLock)
			if err != nil || !free {
				t.Fatalf("guard lock: %v", err)
			}
			if err := e.Guard(entry.ID, lock); err != nil {
				t.Fatal(err)
			}
			got, err := e.Store.load(entry.ID)
			if err != nil || !got.finished() || got.Outcome.Recovery != "unverified" {
				t.Fatalf("guard result: %+v %v", got, err)
			}
		}
		if m.state["lock"] != "requested" || (guarded && m.writes != 0) || (!guarded && m.writes != 1) {
			t.Fatalf("lock reverted: %+v", m)
		}
	}
}

func TestOrdinaryConfigStillRestoresAfterDisconnect(t *testing.T) {
	m := &disconnectedModem{state: State{"mode": "old"}}
	e := &Engine{Store: Store{Dir: t.TempDir()}, Device: m}
	if err := e.Store.prepare(); err != nil {
		t.Fatal(err)
	}
	entry := &Entry{Schema: schema, ID: "20261210T120000.000000000-00000002", Prior: State{"mode": "old"}, Operation: Operation{
		Kind: "config", Disrupts: true, Polls: 1, Changes: []contract.Change{{Key: "mode", From: "old", To: "new"}},
	}}
	out := e.apply(entry)
	if m.state["mode"] != "old" || m.writes != 2 || !out.Restored || out.Result != contract.ResultFailed {
		t.Fatalf("%+v %+v", m, out)
	}
}
