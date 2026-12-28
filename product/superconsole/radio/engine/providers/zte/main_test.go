package zte

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"os"
	"strings"
	"testing"

	"modemctl/contract"
	"modemctl/mc7510/modem"
)

type refusing struct{ sent []string }

func (r *refusing) Call(string, string, ...string) (map[string]any, error) {
	return map[string]any{}, nil
}
func (r *refusing) Read(c string) (string, error)  { r.sent = append(r.sent, c); return "OK\r\n", nil }
func (r *refusing) Query(c string) (string, error) { r.sent = append(r.sent, c); return "OK\r\n", nil }

func capture(t *testing.T, fn func() int) (string, int) {
	t.Helper()
	read, write, _ := os.Pipe()
	old := os.Stdout
	os.Stdout = write
	code := fn()
	os.Stdout = old
	write.Close()
	var out bytes.Buffer
	io.Copy(&out, read)
	return out.String(), code
}

// The adapter has no write route. This is the list it may ever answer in R2.
func TestOnlyReadsAreOffered(t *testing.T) {
	for object, methods := range objects {
		for name := range methods {
			switch name {
			case "get_exploration", "get_capabilities", "get_status", "get_config", "get_state", "get_radio", "dump", "at_classify", "at_read", "validate_whitelist":
			default:
				t.Fatalf("%s.%s is not a read", object, name)
			}
		}
	}
}

func TestUnknownCallsAreRefused(t *testing.T) {
	m := &refusing{}
	for _, args := range [][]string{{"call", "submit"}, {"call", "plan_config"}, {"call", "cancel_scan"}, {"call"}, {}} {
		if _, code := capture(t, func() int { return run("superconsole.radio", args, strings.NewReader(""), m) }); code != 2 {
			t.Fatalf("%v: exit %d", args, code)
		}
	}
	if len(m.sent) != 0 {
		t.Fatalf("reached the modem: %v", m.sent)
	}
}

func TestListCarriesArgumentSchemas(t *testing.T) {
	out, code := capture(t, func() int { return run("superconsole.radio", []string{"list"}, nil, &refusing{}) })
	var list map[string]map[string]any
	if code != 0 || json.Unmarshal([]byte(out), &list) != nil || list["get_state"]["area"] != "" || list["at_read"]["command"] != "" {
		t.Fatalf("%d: %s", code, out)
	}
}

func TestUnknownAreaIsAStableError(t *testing.T) {
	out, _ := capture(t, func() int {
		return run("superconsole.radio", []string{"call", "get_state"}, strings.NewReader(`{"area":"bogus"}`), &refusing{})
	})
	var r contract.Reply
	if json.Unmarshal([]byte(out), &r) != nil || r.OK || r.Error.Code != "unsupported_read" || r.Version != 2 {
		t.Fatal(out)
	}
}

func TestBadRequestsAreRefused(t *testing.T) {
	out, _ := capture(t, func() int {
		return run("superconsole.radio", []string{"call", "get_state"}, strings.NewReader(`{`), &refusing{})
	})
	if !strings.Contains(out, "invalid_request") {
		t.Fatal(out)
	}
}

func TestClassifyTellsPagesWhatIsWhat(t *testing.T) {
	for command, want := range map[string]bool{"AT+CSQ?": true, "AT+CFUN=0": false, "AT+COPS=?": false} {
		out, _ := capture(t, func() int {
			body, _ := json.Marshal(map[string]string{"command": command})
			return run("superconsole.radio", []string{"call", "at_classify"}, bytes.NewReader(body), &refusing{})
		})
		var r struct {
			Value struct {
				ReadOnly bool   `json:"read_only"`
				Refused  string `json:"refused"`
			} `json:"value"`
		}
		if json.Unmarshal([]byte(out), &r) != nil || r.Value.ReadOnly != want {
			t.Fatalf("%s: %s", command, out)
		}
	}
}

type silent struct{ refusing }

func (s *silent) Query(string) (string, error) { return "", errors.New("timeout") }

func TestNoAnswerIsNotARefusal(t *testing.T) {
	call := func(m modem.Modem, command string) string {
		out, _ := capture(t, func() int {
			body, _ := json.Marshal(map[string]string{"command": command})
			return run("superconsole.radio", []string{"call", "at_read"}, bytes.NewReader(body), m)
		})
		return out
	}
	if out := call(&silent{}, "AT+CGMR?"); !strings.Contains(out, "at_failed") {
		t.Fatal(out)
	}
	m := &refusing{}
	for _, c := range []string{"AT+CFUN=0", "AT+COPS=?"} {
		if out := call(m, c); !strings.Contains(out, "at_refused") {
			t.Fatal(out)
		}
	}
	if len(m.sent) != 0 {
		t.Fatalf("reached the modem: %v", m.sent)
	}
}
