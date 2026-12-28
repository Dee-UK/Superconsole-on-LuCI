package zte

import (
	"bytes"
	"encoding/json"
	"os"
	"path/filepath"
	"testing"

	"modemctl/contract"
	v3 "modemctl/contract/v3"
	"modemctl/control"
	"modemctl/mc7510/sim"
)

func TestCommonReadsAndWriteBoundary(t *testing.T) {
	m := &refusing{}
	for _, tc := range []struct {
		args     []string
		ok       bool
		contract int
	}{
		{[]string{"capabilities"}, true, 3},
		{[]string{"status"}, true, 2},
		{[]string{"get_locks"}, true, 0},
		{[]string{"get_scan"}, true, 0},
		{[]string{"get_job"}, true, 0},
		{[]string{"submit", `{"kind":"config","confirmed":true}`}, false, 0},
		{[]string{"at_write", `{"command":"AT+CFUN=0","allow_write":true}`}, false, 0},
	} {
		t.Run(tc.args[0], func(t *testing.T) {
			var out bytes.Buffer
			if code := runCommon(&out, tc.args, m); code != 0 {
				t.Fatalf("child exit code %d", code)
			}
			var r struct {
				OK       bool   `json:"ok"`
				Version  int    `json:"version"`
				Provider string `json:"provider"`
				Value    struct {
					Contract int `json:"contract"`
				} `json:"value"`
				Error *struct {
					Code string `json:"code"`
				} `json:"error"`
			}
			if err := json.Unmarshal(out.Bytes(), &r); err != nil || r.OK != tc.ok ||
				r.Version != v3.Version || r.Provider != "zte-mc7510" || r.Value.Contract != tc.contract ||
				(!tc.ok && (r.Error == nil || r.Error.Code != "unsupported")) {
				t.Fatalf("common reply: %s, parse %v", out.Bytes(), err)
			}
		})
	}
	for _, command := range m.sent {
		if command != "AT+EDMFAPP=6,4" {
			t.Fatalf("unexpected stock modem call %q", command)
		}
	}
}

func TestCommonWriteKeepsReviewedHashAndConfirmation(t *testing.T) {
	dir := t.TempDir()
	if err := sim.Create(dir, sim.Modem{Settings: map[string]string{"mode": "prior"}}); err != nil {
		t.Fatal(err)
	}
	old := engine
	t.Cleanup(func() { engine = old })
	spawns := 0
	engine = &control.Engine{
		Store:  control.Store{Dir: filepath.Join(dir, "jobs"), Keep: 4},
		Device: sim.Device{Dir: dir},
		Plans: func(kind string, data map[string]any, state control.State) (control.Operation, error) {
			return control.Operation{Kind: kind, Changes: []contract.Change{
				{Key: "mode", From: state["mode"], To: data["mode"].(string)},
			}}, nil
		},
		Spawn: func(verb, id string, lock *os.File) error {
			if verb != "job" || id == "" || lock == nil {
				t.Fatal("protected worker was not given its lock")
			}
			spawns++
			return nil
		},
	}
	m := &refusing{}
	var buf bytes.Buffer
	runCommon(&buf, []string{"plan_config", `{"kind":"config","data":{"mode":"new"}}`}, m)
	var plan struct {
		OK    bool          `json:"ok"`
		Value contract.Plan `json:"value"`
	}
	if err := json.Unmarshal(buf.Bytes(), &plan); err != nil || !plan.OK || plan.Value.StateHash == "" {
		t.Fatalf("unable to create plan: %s", buf.Bytes())
	}
	for _, row := range []struct {
		hash      string
		confirmed bool
		errCode   string
	}{
		{"", true, "stale_plan"},
		{"stale", true, "stale_plan"},
		{plan.Value.StateHash, false, "confirmation_required"},
		{plan.Value.StateHash, true, ""},
	} {
		buf.Reset()
		args, _ := json.Marshal(map[string]any{
			"kind": "config", "data": map[string]any{"mode": "new"}, "confirmed": row.confirmed, "state_hash": row.hash,
		})
		runCommon(&buf, []string{"submit", string(args)}, m)
		var reply contract.Reply
		if err := json.Unmarshal(buf.Bytes(), &reply); err != nil || reply.OK != (row.errCode == "") ||
			(!reply.OK && (reply.Error == nil || reply.Error.Code != row.errCode)) {
			t.Fatalf("%q: %s", row.errCode, buf.Bytes())
		}
	}
	if spawns != 1 {
		t.Fatalf("protected worker launches: %d", spawns)
	}
}

// Exercise only the retained service protocol, without a modem or message transport.
func TestRetainedCapabilitiesAndMessages(t *testing.T) {
	dir := t.TempDir()
	sms, prepared, at := messagesProgram, messagesPrepared, atPlugin
	t.Cleanup(func() { messagesProgram, messagesPrepared, atPlugin = sms, prepared, at })
	messagesProgram = filepath.Join(dir, "adminctl")
	messagesPrepared = filepath.Join(dir, "prepared")
	atPlugin = filepath.Join(dir, "superconsole.at")
	call := func(args ...string) map[string]any {
		t.Helper()
		var out bytes.Buffer
		runCommon(&out, args, &refusing{})
		var reply map[string]any
		if err := json.Unmarshal(out.Bytes(), &reply); err != nil {
			t.Fatal(err)
		}
		return reply
	}
	check := func(state string) {
		t.Helper()
		features := call("capabilities")["value"].(map[string]any)["features"].(map[string]any)
		for _, k := range []string{"sms", "at.console"} {
			if features[k].(map[string]any)["state"] != state {
				t.Fatalf("%s: %v", k, features[k])
			}
		}
	}
	check("temporarily_unavailable")
	if err := os.WriteFile(atPlugin, []byte("#!/bin/sh\nexit 0\n"), 0700); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(messagesProgram, []byte(`#!/bin/sh
case "$2" in
  get_status) echo '{"ok":true,"value":{"capacity_available":true,"capacity":{"sms_nv_rev_total":2}}}' ;;
  list_messages) echo '{"ok":true,"value":{"messages":[{"direction":"sent"},{"direction":"received"}]}}' ;;
  prepare_message) echo '{"ok":true,"value":{"id":"demo"}}' ;;
  submit_message) echo '{"ok":true,"value":{"accepted":true}}' ;;
  *) exit 1 ;;
esac
`), 0700); err != nil {
		t.Fatal(err)
	}
	check("supported")
	if call("msg_status")["value"].(map[string]any)["received"] != float64(2) {
		t.Fatal("missing status")
	}
	page := call("msg_list", `{"source":"received","offset":0,"limit":10}`)
	if len(page["value"].(map[string]any)["messages"].([]any)) != 1 {
		t.Fatal("received filter")
	}
	if call("msg_prepare", `{"to":"123","text":"fixture"}`)["ok"] != true {
		t.Fatal("prepare")
	}
	if call("msg_submit", `{"id":"demo","confirmed":false}`)["ok"] != false {
		t.Fatal("confirmation required")
	}
	for _, want := range []bool{true, false} {
		if call("msg_submit", `{"id":"demo","confirmed":true}`)["ok"] != want {
			t.Fatal("one confirmed submission per preparation")
		}
	}
}
