package zte

import (
	"bytes"
	"encoding/json"
	"os"
	"path/filepath"
	"testing"

	"modemctl/contract"
	"modemctl/control"
	"modemctl/mc7510/modem"
	"modemctl/mc7510/write"
	"modemctl/providers/mtkendc"
)

type enforcementModem struct{ refusing }

func (m *enforcementModem) Read(cmd string) (string, error) {
	if !modem.ReadOnly(cmd) {
		panic("read outside allowlist")
	}
	switch cmd {
	case mtkendc.FlagRead:
		return "+ESBP: 1\r\nOK", nil
	case mtkendc.LTECheckRead:
		return "+ESBP: 1\r\nOK", nil
	case mtkendc.FallbackRead:
		return "+ESBP: 0\r\nOK", nil
	case mtkendc.ListRead:
		return "+ECACOMB: \"b3AA-n78AA\"\r\nOK", nil
	}
	panic(cmd)
}

func TestEnforcementBoundary(t *testing.T) {
	m := &enforcementModem{}
	var out bytes.Buffer
	runCommon(&out, []string{"plan_whitelist", `{"data":{"native":"endc_enforcement"}}`}, m)
	var r struct {
		OK    bool
		Value mtkendc.State
	}
	if err := json.Unmarshal(out.Bytes(), &r); err != nil || !r.OK || r.Value.Enabled == nil || !*r.Value.Enabled || r.Value.LTECheck == nil || !*r.Value.LTECheck || r.Value.Entries == nil || *r.Value.Entries != 1 {
		t.Fatalf("read: %s", out.String())
	}
	d := write.Device{Enabled: filepath.Join(t.TempDir(), "writes")}
	data := map[string]any{"enabled": false, "revision": r.Value.Revision}
	if _, err := d.Plan(mtkendc.Kind, data, nil); err == nil {
		t.Fatal("planned without whitelist gate")
	}
	if err := os.WriteFile(d.Enabled, []byte(write.Whitelist+"\n"), 0600); err != nil {
		t.Fatal(err)
	}
	if op, err := d.Plan(mtkendc.Kind, data, nil); err != nil || !op.Disrupts {
		t.Fatal(op, err)
	}
	if err := os.WriteFile(d.Enabled, nil, 0600); err != nil {
		t.Fatal(err)
	}
	if got := d.EnforceENDC(control.Task{Data: data}); got.Result != contract.ResultFailed {
		t.Fatal(got)
	}
	old := engine
	t.Cleanup(func() { engine = old })
	engine = &control.Engine{}
	out.Reset()
	runCommon(&out, []string{"submit", `{"kind":"wl_endc","confirmed":false}`}, m)
	if !bytes.Contains(out.Bytes(), []byte("confirmation_required")) {
		t.Fatal(out.String())
	}
}
