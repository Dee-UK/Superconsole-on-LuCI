//go:build operatortool

package mc7510

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
)

func TestSavedModemSessionIsolation(t *testing.T) {
	dir := t.TempDir()
	body := []byte(`{"router":"http://192.168.254.1","session_cache":"` + filepath.ToSlash(filepath.Join(dir, "shared.json")) + `","ssh_identity":"same-key","ssh_known_hosts":"same-trust"}`)
	configs := []string{filepath.Join(dir, "polish.json"), filepath.Join(dir, "ukl.json")}
	var cfgs []Config
	for _, p := range configs {
		if err := os.WriteFile(p, body, 0600); err != nil {
			t.Fatal(err)
		}
		c, e := loadConfig(p)
		if e != nil {
			t.Fatal(e)
		}
		cfgs = append(cfgs, c)
	}
	a, b := sessionCachePath(cfgs[0]), sessionCachePath(cfgs[1])
	if a == b || a == cfgs[0].SessionCache {
		t.Fatal("different saved units share a web-session file")
	}
	if err := saveSession(a, Session{Router: cfgs[0].Router, Token: "polish-token"}); err != nil {
		t.Fatal(err)
	}
	if _, err := loadSession(b, cfgs[1].Router); err == nil {
		t.Fatal("UKL read the Polish token")
	}
	if err := saveSession(b, Session{Router: cfgs[1].Router, Token: "ukl-token"}); err != nil {
		t.Fatal(err)
	}
	first, err := loadSession(a, cfgs[0].Router)
	if err != nil || first.Token != "polish-token" {
		t.Fatal("UKL overwrote the Polish session", err)
	}
	again, e := loadConfig(configs[0])
	if e != nil || sessionCachePath(again) != a {
		t.Fatal("unstable cache location", e)
	}
	again.SSHKnownHosts = "new-unit-trust"
	if sessionCachePath(again) == a {
		t.Fatal("changed device trust reuses the old session")
	}
	encoded, _ := json.Marshal(cfgs[0])
	var written map[string]any
	json.Unmarshal(encoded, &written)
	if _, ok := written["sessionScope"]; ok {
		t.Fatal("internal scope persisted")
	}
	// A save/reload must not repeatedly nest the derived cache path.
	if string(written["session_cache"].(string)) != cfgs[0].SessionCache {
		t.Fatal("derived runtime cache overwrote user configuration")
	}
}
