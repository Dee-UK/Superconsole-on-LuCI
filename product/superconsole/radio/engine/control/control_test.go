package control

import (
	"errors"
	"os"
	"testing"
	"time"

	"modemctl/contract"
)

// memory is enough for the paths that never reach a write.
type memory struct {
	state  State
	writes int
}

func (m *memory) Read() (State, error)       { return m.state, nil }
func (m *memory) Write(string, string) error { m.writes++; return nil }
func (m *memory) Connected() (bool, error)   { return true, nil }

func engineFor(t *testing.T, spawn func(string, string, *os.File) error) (*Engine, *memory) {
	t.Helper()
	m := &memory{state: State{"mode": "auto"}}
	return &Engine{Store: Store{Dir: t.TempDir(), Keep: 4}, Device: m, Spawn: spawn, Plans: func(kind string, _ map[string]any, s State) (Operation, error) {
		return Operation{Kind: kind, Polls: 1, Changes: []contract.Change{{Key: "mode", From: s["mode"], To: "lte"}}}, nil
	}}, m
}

func TestHashFollowsTheStateNotItsOrder(t *testing.T) {
	a, b := State{"a": "1", "b": "2"}, State{"b": "2", "a": "1"}
	if Hash(a) != Hash(b) || Hash(a) == Hash(State{"a": "1", "b": "3"}) {
		t.Fatal("hash")
	}
}

func TestCompareNeverCallsAMissingSettingMatched(t *testing.T) {
	for _, c := range []struct {
		state, want State
		verdict     string
	}{
		{State{"a": "1"}, State{"a": "1"}, matched},
		{State{"a": "2"}, State{"a": "1"}, differs},
		{State{}, State{"a": "1"}, unproven},
		{State{"b": "2"}, State{"a": "1", "b": "1"}, differs},
	} {
		if got := compare(c.state, c.want); got != c.verdict {
			t.Fatalf("%v %v: %s", c.state, c.want, got)
		}
	}
}

func TestGuardLimitCoversEveryBound(t *testing.T) {
	op := Operation{Changes: make([]contract.Change, 3), Polls: 8, Interval: 750 * time.Millisecond, Settle: time.Minute}
	if op.limit() < 3*writeBound+6*time.Second+time.Minute {
		t.Fatal(op.limit())
	}
}

func TestAJobThatCannotStartSendsNothing(t *testing.T) {
	e, m := engineFor(t, func(string, string, *os.File) error { return errors.New("no") })
	job, err := e.Submit("config", nil, Hash(m.state))
	if err != nil || !job.Done || job.Result.Result != contract.ResultFailed || m.writes != 0 {
		t.Fatalf("%+v %v", job, err)
	}
}

func TestNoWriteHappensWithoutAGuard(t *testing.T) {
	var id string
	e, m := engineFor(t, func(verb, got string, _ *os.File) error {
		if verb == "job" {
			id = got
			return nil
		}
		return errors.New("no")
	})
	if _, err := e.Submit("config", nil, Hash(m.state)); err != nil {
		t.Fatal(err)
	}
	lock, free, err := e.Store.take(operationLock)
	if err != nil || !free {
		t.Fatal(free, err)
	}
	if e.Run(id, lock) == nil {
		t.Fatal("ran without a guard")
	}
	entry, err := e.Store.load(id)
	if err != nil || !entry.finished() || entry.Outcome.Result != contract.ResultFailed || m.writes != 0 {
		t.Fatalf("%+v %v", entry, err)
	}
}

func TestTheJournalIsPrivate(t *testing.T) {
	e, m := engineFor(t, func(string, string, *os.File) error { return nil })
	job, err := e.Submit("config", nil, Hash(m.state))
	if err != nil {
		t.Fatal(err)
	}
	path, _ := e.Store.path(job.ID)
	info, err := os.Stat(path)
	if err != nil || info.Mode().Perm() != 0o600 {
		t.Fatal(info, err)
	}
	if entry, err := e.Store.load(job.ID); err != nil || entry.Prior["mode"] != "auto" {
		t.Fatalf("%+v %v", entry, err)
	}
}

func TestAWrongRecordIsRefused(t *testing.T) {
	e, _ := engineFor(t, nil)
	if _, err := e.Store.path("../../etc/passwd"); err == nil {
		t.Fatal("path")
	}
}
