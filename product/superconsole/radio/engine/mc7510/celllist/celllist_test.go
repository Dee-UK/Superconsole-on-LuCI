package celllist

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"modemctl/contract"
	"modemctl/control"
	"modemctl/mc7510/modem"
	wire "modemctl/mipc/celllist"
)

type radio struct {
	pci, channel string
	reselects    int
	refuse       bool
	silent       bool
}

func (m *radio) Call(object, method string, _ ...string) (map[string]any, error) {
	return map[string]any{"lte_pci": m.pci, "wan_active_channel": m.channel}, nil
}
func (m *radio) Read(string) (string, error)         { return "", errors.New("no") }
func (m *radio) Query(string) (string, error)        { return "", errors.New("no") }
func (m *radio) Change(string, string, string) error { return errors.New("no") }
func (m *radio) SetLTEBands(string) error            { return errors.New("no") }
func (m *radio) Raw(string) (string, error)          { return "", errors.New("no") }
func (m *radio) Reselect() error {
	m.reselects++
	if m.refuse {
		return fmt.Errorf("%w: no", modem.ErrRejected)
	}
	if m.silent {
		return errors.New("no answer")
	}
	return nil
}

// helper confirms every request, or does what the script says, and logs what it was sent.
func runner(t *testing.T, m *radio, script string, up bool) Runner {
	t.Helper()
	dir, _ := os.MkdirTemp("", "sc")
	t.Cleanup(func() { os.RemoveAll(dir) })
	if script == "" {
		script = `echo SUBMITTING; t=$(echo "$1" | cut -c25-28); echo "CONFIRM 8419542400000000100" | tr -d '\n'; echo "04e04${t}08000000040000000000"`
	}
	path := filepath.Join(dir, "helper")
	os.WriteFile(path, []byte("#!/bin/sh\necho \"$1\" >> \"$0.sent\"\n"+script+"\n"), 0o700)
	return Runner{M: m, Helper: path, Dir: filepath.Join(dir, "list"), Connected: func() (bool, error) { return up, nil }, Settle: 40 * time.Millisecond, Poll: 5 * time.Millisecond}
}

func sent(t *testing.T, r Runner) []string {
	t.Helper()
	raw, _ := os.ReadFile(r.Helper + ".sent")
	return strings.Fields(string(raw))
}

func work(r Runner, data map[string]any) contract.Outcome {
	return r.Work(control.Task{Data: data, Progress: func(string) {}})
}

var one = map[string]any{"cells": []any{map[string]any{"rat": "lte", "channel": "1300", "pci": "any"}}}

func TestAListOnTheServingCellIsProven(t *testing.T) {
	m := &radio{pci: "100", channel: "1300"}
	r := runner(t, m, "", true)
	out := work(r, one)
	if out.Result != contract.ResultVerified || m.reselects != 1 {
		t.Fatalf("%+v %d", out, m.reselects)
	}
	if last := r.Last(); last == nil || last.Outcome != wire.Accepted || len(last.Cells) != 1 || !strings.Contains(last.Summary, "on the list") {
		t.Fatalf("%+v", last)
	}
}

func TestAcceptedButNotServedIsOnlyAcknowledged(t *testing.T) {
	m := &radio{pci: "100", channel: "9999"}
	if out := work(runner(t, m, "", true), one); out.Result != contract.ResultAcknowledged {
		t.Fatalf("%+v", out)
	}
}

func TestARejectionIsNotReselected(t *testing.T) {
	m := &radio{}
	r := runner(t, m, `echo SUBMITTING; t=$(echo "$1" | cut -c25-28); echo "CONFIRM 84195424000000001000" | tr -d '\n'; echo "4e04${t}08000000040005000000"`, true)
	if out := work(r, one); out.Result != contract.ResultFailed || m.reselects != 0 || !strings.Contains(out.Detail, "status 5") {
		t.Fatalf("%+v %d", out, m.reselects)
	}
}

func TestAnUnknownAnswerIsNeverResent(t *testing.T) {
	m := &radio{}
	r := runner(t, m, `echo SUBMITTING; echo 'UNKNOWN confirmation not received'; exit 4`, true)
	if out := work(r, one); out.Result != contract.ResultUnknown || m.reselects != 0 || len(sent(t, r)) != 1 {
		t.Fatalf("%+v", out)
	}
}

func TestABusyChannelSendsNothing(t *testing.T) {
	r := runner(t, &radio{}, `echo 'NOT_SENT busy'; exit 3`, true)
	if out := work(r, one); out.Result != contract.ResultFailed || !strings.Contains(out.Detail, "Nothing was sent") {
		t.Fatalf("%+v", out)
	}
	if r.Last() != nil {
		t.Fatal("a request that was not sent was recorded")
	}
}

func TestALostConnectionRetainsTheRequestedList(t *testing.T) {
	m := &radio{pci: "100", channel: "1300"}
	r := runner(t, m, "", false)
	out := work(r, one)
	if out.Result != contract.ResultAcknowledged || out.Recovery != "unverified" || len(sent(t, r)) != 1 || m.reselects != 1 {
		t.Fatalf("%+v %d %d", out, len(sent(t, r)), m.reselects)
	}
	last := r.Last()
	if last == nil || last.Cleared || last.Outcome != wire.Accepted || len(last.Cells) != 1 || !strings.Contains(last.Summary, "retained") {
		t.Fatalf("lost request intent: %+v", last)
	}
}

func TestClearIsOnlyAcknowledged(t *testing.T) {
	m := &radio{}
	r := runner(t, m, "", true)
	if out := work(r, map[string]any{"clear": true}); out.Result != contract.ResultAcknowledged || m.reselects != 1 {
		t.Fatalf("%+v", out)
	}
}

func TestReselectionProblemsAreSaid(t *testing.T) {
	for _, m := range []*radio{{refuse: true}, {silent: true}} {
		if out := work(runner(t, m, "", true), one); out.Result != contract.ResultAcknowledged || !strings.Contains(out.Detail, "reselection") {
			t.Fatalf("%+v", out)
		}
	}
}
