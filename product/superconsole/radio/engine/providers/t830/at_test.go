package t830

import (
	"bytes"
	"context"
	"encoding/json"
	"strings"
	"testing"
)

func runAT(t *testing.T, at controller, args ...string) response {
	t.Helper()
	var out bytes.Buffer
	if Run(args, &out, nil, func() *simControl { return nil }, func() *Changes { return nil }, func() controller { return at }) != 0 {
		t.Fatal("nonzero exit")
	}
	var r response
	if err := json.Unmarshal(out.Bytes(), &r); err != nil {
		t.Fatal(err)
	}
	return r
}

func TestATClassification(t *testing.T) {
	for c, read := range map[string]bool{
		"ATI": true, "at+csq": true, " AT+COPS? ": true, "AT+ERAT?": true, "AT+EPBSE=?": true, "AT^SYSINFO?": true,
		"AT+COPS=?": false, "AT+CFUN=0": false, "AT+CFUN?;+CFUN=0": false, "AT+CSQ;+CFUN=0": false,
		"AT+ERAT=3,0": false, "ATD123;": false, "AT+CGMR\r\nAT+CFUN=0": false, "": false, "AT+C SQ": false,
	} {
		if got := atReadOnly(strings.ToUpper(atLine(c))); got != read {
			t.Errorf("%q: read only %v, want %v", c, got, read)
		}
		if _, err := controlArgs("at-read", strings.ToUpper(atLine(c))); (err == nil) != read {
			t.Errorf("%q: adapter argument accepted %v, want %v", c, err == nil, read)
		}
	}
}

func TestATClassifyTellsThePageWhy(t *testing.T) {
	v := runAT(t, nil, "at_classify", `{"command":"AT+COPS=?"}`).Value.(map[string]any)
	if v["read_only"] != false || v["refused"] == "" {
		t.Fatalf("network search not refused: %v", v)
	}
	v = runAT(t, nil, "at_classify", `{"command":"at+csq"}`).Value.(map[string]any)
	if v["read_only"] != true || v["refused"] != "" {
		t.Fatalf("read refused: %v", v)
	}
	v = runAT(t, nil, "at_classify", `{"command":"AT+CFUN=4"}`).Value.(map[string]any)
	if v["read_only"] != false || v["refused"] != "" {
		t.Fatalf("write not offered to the write path: %v", v)
	}
	for _, c := range []string{`AT+EGMR=1,7,"1"`, "AT+CFUN?;+CFUN=0", "AT+CSQ\nAT+CFUN=0"} {
		raw, _ := json.Marshal(map[string]string{"command": c})
		if v := runAT(t, nil, "at_classify", string(raw)).Value.(map[string]any); v["refused"] == "" {
			t.Fatalf("%q not refused: %v", c, v)
		}
	}
}

func TestATReadSendsOnlyClassifiedReads(t *testing.T) {
	var sent []string
	at := func(_ context.Context, op, arg string) (string, error) {
		sent = append(sent, op+" "+arg)
		return "+CSQ: 20,99\nOK", nil
	}
	r := runAT(t, at, "at_read", `{"command":"at+csq"}`)
	if !r.OK || r.Value.(map[string]any)["response"] != "+CSQ: 20,99\nOK" || r.Value.(map[string]any)["command"] != "AT+CSQ" {
		t.Fatalf("read: %+v", r)
	}
	if r := runAT(t, at, "at_read", `{"command":"AT+CFUN=0","allow_write":true}`); r.OK || r.Error.Code != "at_refused" {
		t.Fatalf("write not refused: %+v", r)
	}
	if len(sent) != 1 || sent[0] != "at-read AT+CSQ" {
		t.Fatalf("sent %v", sent)
	}
	if r := runAT(t, nil, "at_read", `{"command":"ATI"}`); r.OK || r.Error.Code != "unsupported" {
		t.Fatalf("no adapter: %+v", r)
	}
}

func TestATConsoleCapability(t *testing.T) {
	f := capabilities(nil, false, true).(map[string]any)["features"].(map[string]feature)["at.console"]
	if f.State != "supported" || f.Write != "classified" {
		t.Fatalf("at.console %+v", f)
	}
	if f := capabilities(nil, false, false).(map[string]any)["features"].(map[string]feature)["at.console"]; f.State == "supported" {
		t.Fatalf("offered without an adapter: %+v", f)
	}
}

func TestATWriteNeedsTheSwitchAndKeepsQuotedCase(t *testing.T) {
	var sent []string
	at := func(_ context.Context, op, arg string) (string, error) {
		if _, err := controlArgs(op, arg); err != nil {
			t.Fatalf("adapter would refuse %s %q: %v", op, arg, err)
		}
		sent = append(sent, op+" "+arg)
		return "OK", nil
	}
	if r := runAT(t, at, "at_write", `{"command":"AT+CFUN=4"}`); r.OK || r.Error.Code != "confirmation_required" {
		t.Fatalf("write without the switch: %+v", r)
	}
	for _, c := range []string{"AT+COPS=?", `AT+EGMR=1,7,"1"`, "at+egmr = 1,7", "AT+CFUN=4;+CFUN=1", ""} {
		raw, _ := json.Marshal(map[string]any{"command": c, "allow_write": true})
		if r := runAT(t, at, "at_write", string(raw)); r.OK || r.Error.Code != "at_refused" {
			t.Fatalf("%q not refused: %+v", c, r)
		}
	}
	r := runAT(t, at, "at_write", `{"command":" AT+CGDCONT=3,\"IP\",\"test.apn\" ","allow_write":true}`)
	if !r.OK || r.Value.(map[string]any)["response"] != "OK" {
		t.Fatalf("write: %+v", r)
	}
	if len(sent) != 1 || sent[0] != `at-write AT+CGDCONT=3,"IP","test.apn"` {
		t.Fatalf("sent %v", sent)
	}
	failing := func(context.Context, string, string) (string, error) { return "", context.DeadlineExceeded }
	if r := runAT(t, failing, "at_write", `{"command":"AT+CFUN=1","allow_write":true}`); r.OK || r.Error.Code != "at_failed" {
		t.Fatalf("no answer: %+v", r)
	}
}
