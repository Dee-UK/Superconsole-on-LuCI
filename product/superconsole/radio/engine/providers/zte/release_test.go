//go:build !simmodem

package zte

import (
	"strings"
	"testing"
)

type untouched struct {
	refusing
	writes int
}

func (u *untouched) Change(string, string, string) error { u.writes++; return nil }
func (u *untouched) SetLTEBands(string) error            { u.writes++; return nil }
func (u *untouched) Raw(string) (string, error)          { u.writes++; return "", nil }
func (u *untouched) Reselect() error                     { u.writes++; return nil }

func TestAReleaseWritesNothingUntilEnabled(t *testing.T) {
	m := &untouched{}
	e, d, _, _ := production(m, t.TempDir(), "/nonexistent", "", t.TempDir())
	if !strings.HasSuffix(e.Store.Dir, "journal") || len(d.Actions()) != 0 {
		t.Fatalf("%+v %v", e.Store, d.Actions())
	}
	engine, device = e, d
	defer func() { engine, device = nil, nil }()
	for _, method := range []string{"plan_config", "submit", "at_write"} {
		out, _ := capture(t, func() int {
			return run("superconsole.radio", []string{"call", method}, strings.NewReader(`{"kind":"reboot","confirmed":true,"allow_write":true,"command":"AT+CFUN=0"}`), m)
		})
		if strings.Contains(out, `"ok":true`) {
			t.Fatalf("%s: %s", method, out)
		}
	}
	if m.writes != 0 {
		t.Fatalf("%d writes", m.writes)
	}
}
