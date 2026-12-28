package y5

import (
	"errors"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"modemctl/core"
)

type gatedHost struct{ invalidated bool }

func (h *gatedHost) InvalidateSessions() { h.invalidated = true }
func (h *gatedHost) AcquireModemOperation(string) (func(), error) {
	return nil, errors.New("operation busy")
}
func (*gatedHost) StartJob(string, func(func(string, ...any)) (any, error)) (map[string]any, error) {
	return nil, core.ErrUnsupported
}
func (*gatedHost) OpenURL(string)      {}
func (*gatedHost) Reveal(string) error { return nil }
func (*gatedHost) DataDir() string     { return "" }
func TestPasswordChangeRevokesAndClearsCredentials(t *testing.T) {
	host := &gatedHost{}
	cache := filepath.Join(t.TempDir(), "token.json")
	if err := os.WriteFile(cache, []byte("old"), 0600); err != nil {
		t.Fatal(err)
	}
	d := &driver{host: host, cfgv: Config{Password: "old-password", TokenCache: cache}, client: &Client{token: "old-token"}}
	d.webAdminChanged()
	if !host.invalidated || d.client.token != "" || d.conf().Password != "" {
		t.Fatal("old authentication survived password update")
	}
	if _, err := os.Stat(cache); !os.IsNotExist(err) {
		t.Fatal("old token cache retained")
	}
}
func TestScanCannotStartDuringAnotherOperation(t *testing.T) {
	d := &driver{host: &gatedHost{}}
	r := httptest.NewRequest("POST", "/api/x/network-scan/start", strings.NewReader(`{"rat":2,"seconds":60}`))
	if _, err := d.apiNetworkScanStart(r); err == nil || err.Error() != "operation busy" {
		t.Fatalf("scan bypassed gate: %v", err)
	}
	if d.scanState.Running {
		t.Fatal("scan launched despite busy gate")
	}
}
func TestRebootVerificationRequiresExpectedInstalledState(t *testing.T) {
	check := rebootCheck{SHA256: "expected", SBPID: 1}
	for _, st := range []LiveState{{Applied: true, PackageSHA256: "other", ActiveSBPID: 1}, {Applied: true, PackageSHA256: "expected", ActiveSBPID: 2}, {Applied: false, PackageSHA256: "expected", ActiveSBPID: 1}} {
		if verifyRebootState(check, st) == nil {
			t.Fatal("incorrect post-reboot state accepted")
		}
	}
	if err := verifyRebootState(check, LiveState{Applied: true, PackageSHA256: "expected", ActiveSBPID: 1}); err != nil {
		t.Fatal(err)
	}
}
