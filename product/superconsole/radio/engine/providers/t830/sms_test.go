package t830

import (
	"context"
	"encoding/json"
	"errors"
	"strings"
	"testing"
	"time"

	"modemctl/smspdu"
)

type fakeSMS struct {
	centre  string
	list    string
	send    string
	sendErr error
	sent    []string
	smsc    []string
	deleted []string
	keep    bool // the modem answers OK to a delete but keeps the message
}

func (f *fakeSMS) run(_ context.Context, op, arg string) (string, error) {
	if _, err := controlArgs(op, arg); err != nil {
		return "", err
	}
	switch op {
	case "sms-status":
		return "+CSCA: \"" + f.centre + "\",145\n+CPMS: \"MT\",2,100,\"MT\",2,100,\"MT\",2,100\nOK", nil
	case "sms-list":
		return f.list, nil
	case "sms-send":
		f.sent = append(f.sent, arg)
		return f.send, f.sendErr
	case "sms-smsc":
		f.smsc = append(f.smsc, arg)
		f.centre = strings.TrimPrefix(arg, "+")
		return "", nil
	case "sms-delete":
		f.deleted = append(f.deleted, arg)
		if f.keep {
			return "deleted", nil
		}
		lines := strings.Split(f.list, "\n")
		var out []string
		for i := 0; i < len(lines); i++ {
			if strings.HasPrefix(lines[i], "+CMGL: "+arg+",") {
				i++
				continue
			}
			out = append(out, lines[i])
		}
		f.list = strings.Join(out, "\n")
		return "deleted", nil
	}
	return "", errors.New("unexpected " + op)
}

const deliverHello = "07917283010010F5040BC87238880900F10000993092516195800AE8329BFD4697D9EC37"

func value(t *testing.T, r response) map[string]any {
	t.Helper()
	if !r.OK {
		t.Fatalf("not ok: %+v", r.Error)
	}
	b, _ := json.Marshal(r.Value)
	var v map[string]any
	json.Unmarshal(b, &v)
	return v
}

func TestMessagesStatusAndList(t *testing.T) {
	ucs, _, _ := smspdu.EncodeSubmit("+447700900123", "out 🙂")
	f := &fakeSMS{centre: "447785016005", list: "+CMGL: 1, 0,, 36\n" + deliverHello + "\n+CMGL: 2, 3,, 20\n" + ucs + "\n+CMGL: 3, 1,, 9\nZZ\nOK"}
	m := messages{run: f.run, dir: t.TempDir()}
	s := value(t, m.status())
	modem := s["modem"].(map[string]any)
	if s["smsc"] != "+447785016005" || modem["storage_used"] != 2.0 || modem["storage_capacity"] != 100.0 || s["received"] != 2.0 || s["unread"] != 1.0 {
		t.Fatalf("%v", s)
	}
	if s["archive"].(map[string]any)["undecoded"] != 1.0 || s["conversations_available"] != true {
		t.Fatalf("%v", s)
	}
	l := value(t, m.list(`{"source":"received","offset":0,"limit":25}`))
	rows := l["messages"].([]any)
	if len(rows) != 3 || l["more"] != false {
		t.Fatalf("%v", l)
	}
	first := rows[0].(map[string]any)
	if first["text"] != "hellohello" || first["contact"] != "27838890001" || first["date"] != "1999-03-29" || first["unread"] != true {
		t.Fatalf("%v", first)
	}
	if rows[1].(map[string]any)["direction"] != "sent" || rows[1].(map[string]any)["text"] != "out 🙂" {
		t.Fatalf("%v", rows[1])
	}
	page := value(t, m.list(`{"source":"conversations","offset":1,"limit":1}`))
	if len(page["messages"].([]any)) != 1 || page["more"] != true || page["next_offset"] != 2.0 {
		t.Fatalf("%v", page)
	}
	if r := m.list(`{"source":"other"}`); r.OK {
		t.Fatal("unknown source accepted")
	}
	f.list = "ERROR"
	if r := m.list(`{"source":"received"}`); r.OK || r.Error.Code != "temporarily_unavailable" {
		t.Fatalf("%+v", r)
	}
}

func TestMessagesSendOnce(t *testing.T) {
	f := &fakeSMS{centre: "447785016005", list: "OK", send: "submitted 17\nOK"}
	m := messages{run: f.run, dir: t.TempDir()}
	for _, bad := range []string{`{"to":"12","text":"x"}`, `{"to":"07700900123","text":""}`, `{"to":"07700900123","text":"<b>"}`,
		`{"to":"07700900123","text":"` + strings.Repeat("ж", 71) + `"}`} {
		if r := m.prepare(bad); r.OK {
			t.Fatalf("%s prepared", bad)
		}
	}
	p := value(t, m.prepare(`{"to":"+447700900123","text":"Hi £5"}`))
	id := p["id"].(string)
	if r := m.submit(`{"id":"` + id + `","confirmed":false}`); r.OK || r.Error.Code != "confirmation_required" {
		t.Fatalf("%+v", r)
	}
	if r := m.submit(`{"id":"` + id + `","confirmed":true}`); !r.OK {
		t.Fatalf("%+v", r.Error)
	}
	if len(f.sent) != 1 || !strings.HasPrefix(f.sent[0], "19 0011000C91447700091032") {
		t.Fatalf("%v", f.sent)
	}
	if r := m.submit(`{"id":"` + id + `","confirmed":true}`); r.OK || r.Error.Code != "request_id_reused" || len(f.sent) != 1 {
		t.Fatalf("second submit: %+v %d", r.Error, len(f.sent))
	}
	h := value(t, m.list(`{"source":"submissions"}`))["messages"].([]any)
	if len(h) != 1 || h[0].(map[string]any)["state"] != "submitted" || h[0].(map[string]any)["text"] != "Hi £5" {
		t.Fatalf("%v", h)
	}
	// A refused send is failed; an interrupted one is unknown. Both are recorded once.
	f.send = "refused +CMS ERROR: 500"
	p = value(t, m.prepare(`{"to":"07700900123","text":"x"}`))
	if r := m.submit(`{"id":"` + p["id"].(string) + `","confirmed":true}`); r.OK || r.Error.Code != "not_submitted" {
		t.Fatalf("%+v", r)
	}
	f.send, f.sendErr = "", errors.New("killed")
	p = value(t, m.prepare(`{"to":"07700900123","text":"y"}`))
	if r := m.submit(`{"id":"` + p["id"].(string) + `","confirmed":true}`); r.OK || r.Error.Code != "submission_unknown" {
		t.Fatalf("%+v", r)
	}
	states := map[string]bool{}
	for _, r := range m.records() {
		states[r.State] = true
	}
	if len(m.records()) != 3 || !states["submitted"] || !states["failed"] || !states["unknown"] {
		t.Fatalf("%+v", m.records())
	}
	// Expired preparation.
	m.now = func() time.Time { return time.Now().Add(-time.Hour) }
	p = value(t, m.prepare(`{"to":"07700900123","text":"z"}`))
	m.now = nil
	if r := m.submit(`{"id":"` + p["id"].(string) + `","confirmed":true}`); r.OK || r.Error.Code != "preparation_expired" {
		t.Fatalf("%+v", r)
	}
	if r := m.submit(`{"id":"../../etc","confirmed":true}`); r.OK {
		t.Fatal("bad id accepted")
	}
}

func TestMessagesCentre(t *testing.T) {
	f := &fakeSMS{centre: "447785016005", list: "OK"}
	m := messages{run: f.run, dir: t.TempDir()}
	if r := m.smsc(`{"number":"+447785016006","expected":"+447700000000","confirmed":true}`); r.OK || r.Error.Code != "settings_changed_refresh_required" {
		t.Fatalf("%+v", r)
	}
	v := value(t, m.smsc(`{"number":"+447785016006","expected":"+447785016005","confirmed":true}`))
	if v["smsc"] != "+447785016006" || len(f.smsc) != 1 {
		t.Fatalf("%v %v", v, f.smsc)
	}
}

func TestSMSControlArgs(t *testing.T) {
	pdu, n, _ := smspdu.EncodeSubmit("07700900123", "hello")
	good := [][2]string{{"sms-status", ""}, {"sms-list", ""}, {"sms-delete", "12"}, {"sms-smsc", "+447785016005"}, {"sms-send", strings.TrimSpace(strings.Join([]string{itoa(n), pdu}, " "))}}
	for _, g := range good {
		if _, err := controlArgs(g[0], g[1]); err != nil {
			t.Fatalf("%v refused: %v", g, err)
		}
	}
	bad := [][2]string{{"sms-list", "x"}, {"sms-delete", ""}, {"sms-delete", "1000"}, {"sms-delete", "1 2"}, {"sms-delete", "-1"}, {"sms-smsc", "AT+X"}, {"sms-send", itoa(n) + " " + strings.ToLower(pdu)}, {"sms-send", itoa(n+1) + " " + pdu},
		{"sms-send", itoa(n) + " " + pdu + "\x1a"}, {"sms-send", "5 0011"}}
	for _, b := range bad {
		if _, err := controlArgs(b[0], b[1]); err == nil {
			t.Fatalf("%q accepted", b)
		}
	}
	r, _ := runMessages(nil, []string{"msg_status"})
	if r.OK {
		t.Fatal("no adapter: messages offered")
	}
	if _, handled := runMessages(nil, []string{"status"}); handled {
		t.Fatal("non-message command handled")
	}
}

func itoa(n int) string { b, _ := json.Marshal(n); return string(b) }

func storedIDs(t *testing.T, m messages) map[string]string {
	t.Helper()
	ids := map[string]string{}
	for _, r := range value(t, m.list(`{"source":"received","offset":0,"limit":25}`))["messages"].([]any) {
		row := r.(map[string]any)
		ids[row["text"].(string)] = row["id"].(string)
	}
	return ids
}

func TestMessagesDelete(t *testing.T) {
	other, _, _ := smspdu.EncodeSubmit("+447700900123", "second")
	f := &fakeSMS{centre: "447785016005", list: "+CMGL: 1, 0,, 36\n" + deliverHello + "\n+CMGL: 4, 3,, 20\n" + other + "\nOK"}
	m := messages{run: f.run, dir: t.TempDir()}
	ids := storedIDs(t, m)
	hello := ids["hellohello"]
	if !smsStoredID.MatchString(hello) || !strings.HasPrefix(hello, "m1-") {
		t.Fatalf("id %q", hello)
	}
	for _, bad := range []string{`{"ids":[],"confirmed":true}`, `{"ids":["m1"],"confirmed":true}`, `{"ids":["x"],"confirmed":true}`,
		`{"ids":["` + hello + `","` + hello + `"],"confirmed":true}`} {
		if r := m.remove(bad); r.OK || r.Error.Code != "invalid_request" {
			t.Fatalf("%s: %+v", bad, r)
		}
	}
	if r := m.remove(`{"ids":["` + hello + `"]}`); r.OK || r.Error.Code != "confirmation_required" || len(f.deleted) != 0 {
		t.Fatalf("unconfirmed: %+v %v", r, f.deleted)
	}
	// A different message now in slot 1: same index, different content.
	stale := "m1-00000000"
	if r := m.remove(`{"ids":["` + stale + `"],"confirmed":true}`); r.OK || r.Error.Code != "messages_changed_refresh_required" || len(f.deleted) != 0 {
		t.Fatalf("stale: %+v %v", r, f.deleted)
	}
	v := value(t, m.remove(`{"ids":["`+hello+`"],"confirmed":true}`))
	if v["outcome"] != "verified" || v["deleted"] != 1.0 || len(f.deleted) != 1 || f.deleted[0] != "1" {
		t.Fatalf("%v %v", v, f.deleted)
	}
	if left := storedIDs(t, m); len(left) != 1 || left["second"] != ids["second"] {
		t.Fatalf("left %v", left)
	}
	// Gone already: refused, nothing more deleted.
	if r := m.remove(`{"ids":["` + hello + `"],"confirmed":true}`); r.OK || r.Error.Code != "messages_changed_refresh_required" || len(f.deleted) != 1 {
		t.Fatalf("again: %+v", r)
	}
	// The modem says OK but keeps it: never claimed.
	f.keep = true
	if r := m.remove(`{"ids":["` + ids["second"] + `"],"confirmed":true}`); r.OK || r.Error.Code != "not_deleted" {
		t.Fatalf("kept: %+v", r)
	}
}

func TestMessagesDeleteSent(t *testing.T) {
	f := &fakeSMS{centre: "447785016005", list: "OK", send: "submitted 7"}
	m := messages{run: f.run, dir: t.TempDir()}
	for _, text := range []string{"one", "two"} {
		p := value(t, m.prepare(`{"to":"+447700900123","text":"`+text+`"}`))
		value(t, m.submit(`{"id":"`+p["id"].(string)+`","confirmed":true}`))
	}
	rows := value(t, m.list(`{"source":"submissions"}`))["messages"].([]any)
	if len(rows) != 2 {
		t.Fatalf("%v", rows)
	}
	first := rows[0].(map[string]any)["id"].(string)
	v := value(t, m.remove(`{"ids":["`+first+`"],"confirmed":true}`))
	if v["outcome"] != "verified" || len(f.deleted) != 0 {
		t.Fatalf("%v", v)
	}
	if rows := value(t, m.list(`{"source":"submissions"}`))["messages"].([]any); len(rows) != 1 || rows[0].(map[string]any)["id"] == first {
		t.Fatalf("%v", rows)
	}
	if r := m.remove(`{"ids":["` + first + `"],"confirmed":true}`); r.OK || r.Error.Code != "messages_changed_refresh_required" {
		t.Fatalf("%+v", r)
	}
}
