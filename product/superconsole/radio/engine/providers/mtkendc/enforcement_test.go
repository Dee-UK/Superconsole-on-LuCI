package mtkendc

import (
	"errors"
	"strings"
	"testing"

	"modemctl/contract"
)

const rows = "b3AA-b7A-n78AA-n78A;b3A-b7AA-b32A-n78AA"

type radio struct {
	flag, fallback, list, mode, check string
	writes                            []string
	ignore, lost                      bool
}

func (r *radio) send(cmd string) (string, error) {
	var body string
	switch cmd {
	case FlagRead:
		body = "+ESBP: " + r.flag
	case LTECheckRead:
		body = "+ESBP: " + r.check
	case FallbackRead:
		body = "+ESBP: " + r.fallback
	case ListRead:
		body = "+ECACOMB: \"\r\n" + r.list + "\r\n\""
	case "AT+CFUN?":
		body = "+CFUN: " + r.mode
	case LTECheckSet + "0", LTECheckSet + "1":
		r.writes = append(r.writes, cmd)
		r.check = cmd[len(cmd)-1:]
	case flagSet + "1", flagSet + "0", fallbackSet + "1", fallbackSet + "0":
		r.writes = append(r.writes, cmd)
		if !r.ignore {
			if strings.HasPrefix(cmd, fallbackSet) {
				r.fallback = cmd[len(cmd)-1:]
			} else {
				r.flag = cmd[len(cmd)-1:]
			}
		}
		if r.lost {
			return "", errors.New("lost response")
		}
	default:
		panic("unexpected command " + cmd)
	}
	return cmd + "\r\n" + body + "\r\n\r\nOK\r\n", nil
}

func TestReads(t *testing.T) {
	r := radio{flag: "1", fallback: "0", list: rows}
	x := Exchange(r.send)
	got, err := x.Read()
	if err != nil || got.Enabled == nil || !*got.Enabled || got.Fallback == nil || *got.Fallback || got.Entries == nil || *got.Entries != 2 || len(got.Revision) != 64 || len(r.writes) > 0 {
		t.Fatal(got, err)
	}
	r.fallback = "unknown"
	r.list = "reset"
	got, err = x.Read()
	if err != nil || got.Enabled == nil || !*got.Enabled || got.Entries != nil || got.Fallback != nil {
		t.Fatal(got, err)
	}
	for _, raw := range []string{"ERROR", "+ESBP: 0", "+ESBP: 0,1\r\nOK", "+ESBP: 1\r\n+ESBP: 0\r\nOK", "+ESBP: 0\r\nERROR\r\nOK"} {
		if _, err := Exchange(func(string) (string, error) { return raw, nil }).Read(); err == nil {
			t.Fatalf("accepted %q", raw)
		}
	}
}

func TestPlan(t *testing.T) {
	rev := strings.Repeat("a", 64)
	for _, bad := range []map[string]any{
		nil, {"enabled": 1, "revision": rev}, {"enabled": true, "revision": "bad"},
		{"enabled": false, "revision": rev, "command": "other"},
		{"fallback": "0", "revision": rev}, {"fallback": true, "revision": "bad"},
		{"enabled": true, "fallback": false, "revision": rev}, {"fallback": false, "enabled": true},
	} {
		if _, err := Plan(bad); err == nil {
			t.Fatal(bad)
		}
	}
	op, err := Plan(map[string]any{"enabled": false, "revision": rev})
	if err != nil || op.Kind != Kind || !op.Disrupts || op.Guard <= 0 {
		t.Fatal(op, err)
	}
	op, err = Plan(map[string]any{"fallback": false, "revision": rev})
	if err != nil || op.Kind != Kind || !op.Disrupts || !strings.Contains(op.Summary[0], "fallback") {
		t.Fatal(op, err)
	}
}

func TestFallback(t *testing.T) {
	for _, tc := range []struct {
		name, initial    string
		want             bool
		result           string
		writes, restarts int
	}{
		{"enable", "0", true, contract.ResultVerified, 1, 1},
		{"disable", "1", false, contract.ResultVerified, 1, 1},
		{"unchanged", "1", true, contract.ResultVerified, 0, 0},
		{"unsupported", "?", false, contract.ResultFailed, 0, 0},
		{"stale", "1", false, contract.ResultFailed, 0, 0},
		{"ignored", "0", true, contract.ResultFailed, 1, 0},
		{"reverted", "1", false, contract.ResultUnknown, 1, 1},
		{"companion changed", "0", true, contract.ResultUnknown, 1, 1},
	} {
		t.Run(tc.name, func(t *testing.T) {
			r := radio{flag: "1", fallback: tc.initial, mode: "1", list: rows, ignore: tc.name == "ignored"}
			x := Exchange(r.send)
			s, err := x.Read()
			if err != nil {
				t.Fatal(err)
			}
			if tc.name == "stale" {
				r.flag = "0"
			}
			restarts := 0
			got := x.apply(map[string]any{"revision": s.Revision, "fallback": tc.want}, func() contract.Outcome {
				restarts++
				if tc.name == "reverted" {
					r.fallback = tc.initial
				}
				if tc.name == "companion changed" {
					r.flag = "0"
				}
				return contract.Outcome{Result: contract.ResultVerified}
			})
			value := "0"
			if tc.want {
				value = "1"
			}
			if got.Result != tc.result || len(r.writes) != tc.writes || restarts != tc.restarts ||
				(tc.writes > 0 && r.writes[0] != `AT+ESBP=5,"SBP_NR_CA_WHITE_LIST_FALLBACK",`+value) {
				t.Fatal(got, r.writes, restarts)
			}
		})
	}
}

func TestSwitch(t *testing.T) {
	for _, tc := range []struct {
		name           string
		edit           func(*radio)
		result         string
		writes, cycles int
	}{
		{"enable", nil, contract.ResultVerified, 1, 1},
		{"disable", nil, contract.ResultVerified, 1, 1},
		{"lost write reply", func(r *radio) { r.lost = true }, contract.ResultVerified, 1, 1},
		{"ignored", func(r *radio) { r.ignore = true }, contract.ResultFailed, 1, 0},
		{"radio off", func(r *radio) { r.mode = "4" }, contract.ResultFailed, 0, 0},
		{"changed rows", func(r *radio) { r.list = strings.ReplaceAll(rows, "b3", "b1") }, contract.ResultFailed, 0, 0},
		{"changed fallback", func(r *radio) { r.fallback = "1" }, contract.ResultFailed, 0, 0},
		{"unavailable", func(r *radio) { r.flag = "?" }, contract.ResultFailed, 0, 0},
		{"no rows", nil, contract.ResultFailed, 0, 0},
		{"bad rows", nil, contract.ResultFailed, 0, 0},
		{"unchanged", nil, contract.ResultVerified, 0, 0},
		{"restart failed", nil, contract.ResultUnknown, 1, 1},
		{"reverted", nil, contract.ResultUnknown, 1, 1},
	} {
		t.Run(tc.name, func(t *testing.T) {
			r := radio{flag: "0", fallback: "0", mode: "1", list: rows}
			want, value := true, "1"
			switch tc.name {
			case "disable":
				r.flag, r.list, want, value = "1", "reset", false, "0"
			case "no rows":
				r.list = ""
			case "bad rows":
				r.list = "b3AA-b7A"
			case "unchanged":
				r.flag = "1"
			}
			x := Exchange(r.send)
			s, err := x.Read()
			if err != nil {
				t.Fatal(err)
			}
			if tc.edit != nil {
				tc.edit(&r)
			}
			cycles := 0
			got := x.apply(map[string]any{"revision": s.Revision, "enabled": want}, func() contract.Outcome {
				cycles++
				if tc.name == "restart failed" {
					return contract.Outcome{Result: contract.ResultUnknown}
				}
				if tc.name == "reverted" {
					r.flag = "0"
				}
				return contract.Outcome{Result: contract.ResultVerified}
			})
			if got.Result != tc.result || cycles != tc.cycles || len(r.writes) != tc.writes || (tc.writes > 0 && r.writes[0] != flagSet+value) {
				t.Fatal(got, r.writes, cycles)
			}
		})
	}
}

func TestLTEReportingCheck(t *testing.T) {
	for _, tc := range []struct {
		initial, gate string
		want, stale   bool
		result        string
		count         int
	}{
		{"1", "1", false, false, contract.ResultVerified, 1},
		{"0", "?", true, false, contract.ResultVerified, 1},
		{"0", "1", false, false, contract.ResultVerified, 0},
		{"?", "1", false, false, contract.ResultFailed, 0},
		{"1", "1", false, true, contract.ResultFailed, 0},
	} {
		r := radio{mode: "1", flag: tc.gate, check: tc.initial, list: "unavailable"}
		x := Exchange(r.send)
		s, err := x.Read()
		if err != nil || s.Entries != nil {
			t.Fatal(s, err)
		}
		if tc.stale {
			r.check = "0"
		}
		cycles := 0
		got := x.apply(map[string]any{"lte_check": tc.want, "revision": s.Revision}, func() contract.Outcome { cycles++; return contract.Outcome{Result: contract.ResultVerified} })
		if got.Result != tc.result || cycles != tc.count || len(r.writes) != tc.count {
			t.Fatal(tc, got, r.writes)
		}
		if tc.count == 1 && r.writes[0] != `AT+ESBP=5,"SBP_ENDC_BC_CHECK_LTE_CA_REPORTED",`+map[bool]string{true: "1", false: "0"}[tc.want] {
			t.Fatal(r.writes)
		}
	}
}
