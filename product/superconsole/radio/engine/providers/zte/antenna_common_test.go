package zte

import (
	"bytes"
	"encoding/json"
	"os"
	"path/filepath"
	"testing"

	"modemctl/contract"
	"modemctl/control"
	"modemctl/mc7510/write"
)

type patternReader struct{ refusing }

func (p *patternReader) Call(obj, method string, args ...string) (map[string]any, error) {
	if method == "get" {
		switch obj {
		case "uci":
			return map[string]any{"values": map[string]any{"odu_as_mode": "rear_directional"}}, nil
		case "zwrt_bsp.ant":
			return map[string]any{"antenna_state": "1"}, nil
		}
	}
	return p.refusing.Call(obj, method, args...)
}
func TestCommonAntenna(t *testing.T) {
	old, gate := engine, device
	t.Cleanup(func() { engine, device = old, gate })
	engine = &control.Engine{}
	d := &write.Device{Enabled: filepath.Join(t.TempDir(), "enabled")}
	device = d
	m := &patternReader{}
	var buf bytes.Buffer
	runCommon(&buf, []string{"get_antenna"}, m)
	var got struct {
		OK    bool
		Value contract.Antenna
	}
	if json.Unmarshal(buf.Bytes(), &got) != nil || !got.OK || got.Value.Mode != "wide" || got.Value.Selected != "omni" {
		t.Fatal(buf.String())
	}
	for _, state := range []string{"none", "classified"} {
		if state == "classified" {
			if err := os.WriteFile(d.Enabled, []byte("antenna\n"), 0600); err != nil {
				t.Fatal(err)
			}
		}
		cap := commonCapabilities(m).Value.(map[string]any)["features"].(map[string]any)["antenna"].(map[string]any)
		if cap["state"] != "supported" || cap["write"] != state {
			t.Fatal(cap)
		}
	}
	buf.Reset()
	runCommon(&buf, []string{"submit", `{"kind":"antenna","confirmed":false}`}, m)
	if !bytes.Contains(buf.Bytes(), []byte("confirmation_required")) {
		t.Fatal(buf.String())
	}
}
