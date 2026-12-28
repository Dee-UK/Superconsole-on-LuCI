//go:build !operatortool

package main

import (
	"bytes"
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

func writeProfile(t *testing.T, body string) string {
	p := filepath.Join(t.TempDir(), "device.json")
	if err := os.WriteFile(p, []byte(body), 0o644); err != nil {
		t.Fatal(err)
	}
	return p
}

func TestSelectProvider(t *testing.T) {
	for _, name := range []string{"mediatek-t750", "zte-mc7510", "simulator"} {
		got, err := selectProvider(writeProfile(t, `{"schema":1,"provider":"`+name+`"}`))
		if err != nil || got != name {
			t.Errorf("%s: got %q, %v", name, got, err)
		}
	}
	for _, bad := range []string{`{"schema":1,"provider":"y5"}`, `{"schema":2,"provider":"simulator"}`, `{"provider":"simulator"}`, `not json`} {
		if _, err := selectProvider(writeProfile(t, bad)); err == nil {
			t.Errorf("accepted %s", bad)
		}
	}
	if _, err := selectProvider(filepath.Join(t.TempDir(), "absent.json")); err == nil {
		t.Error("accepted a missing profile")
	}
}

func TestSimulatorStatusReply(t *testing.T) {
	var out bytes.Buffer
	if rc := simMain([]string{"status"}, &out); rc != 0 {
		t.Fatalf("rc %d", rc)
	}
	var r struct {
		OK       bool   `json:"ok"`
		Version  int    `json:"version"`
		Provider string `json:"provider"`
		Value    struct {
			Aggregation struct {
				Useful *bool `json:"useful_aggregation"`
				RFVal  int   `json:"rf_validated_count"`
			} `json:"aggregation"`
		} `json:"value"`
	}
	if err := json.Unmarshal(out.Bytes(), &r); err != nil {
		t.Fatal(err)
	}
	if !r.OK || r.Version != 3 || r.Provider != "simulator" || r.Value.Aggregation.Useful == nil || !*r.Value.Aggregation.Useful || r.Value.Aggregation.RFVal != 1 {
		t.Fatalf("%s", out.String())
	}
	if simMain([]string{"bogus"}, &out) != 2 {
		t.Error("unknown action accepted")
	}
}

// The release engine must not contain the ZTE simulated modem (simmodem), nor any
// operator tooling: SSH clients, terminal prompts or the legacy host driver.
func TestReleaseEngineExcludesSimulatedModemAndOperatorTooling(t *testing.T) {
	raw, err := exec.Command("go", "list", "-deps", ".").Output()
	if err != nil {
		t.Fatal(err)
	}
	for _, banned := range []string{"mc7510/sim", "golang.org/x/crypto/ssh", "golang.org/x/term", "modemctl/drivers/mc7510"} {
		if strings.Contains(string(raw), banned) {
			t.Errorf("release engine depends on %s", banned)
		}
	}
}

func TestUnknownProviderCannotStartAutomaticOwner(t *testing.T) {
	p := filepath.Join(t.TempDir(), "profile.json")
	if err := os.WriteFile(p, []byte(`{"schema":1,"provider":"unregistered","connection":"simulator"}`), 0600); err != nil {
		t.Fatal(err)
	}
	if rc := serviceMain(p, "serve", nil); rc != 2 {
		t.Fatalf("unknown provider admitted: %d", rc)
	}
}
