//go:build operatortool

package mc7510

import (
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestUSBSelection(t *testing.T) {
	// The modem advertises its identity in some modes, and nothing at all in
	// the root-ADB debug mode (how it actually appears when connected).
	identified := "List of devices attached\n0123456789ABCDEF device usb:1 product:mt7990 model:MC7510\n"
	bare := "List of devices attached\n0123456789ABCDEF device usb:1-1 transport_id:7\n"
	for _, raw := range []string{identified, bare} {
		if got, e := selectUSBDevice(raw); e != nil || got != "0123456789ABCDEF" {
			t.Fatalf("%q %v", got, e)
		}
	}
	// A lone MC7510 is still found when an unrelated phone is also attached.
	withPhone := bare + "FEDCBA9876543210 device usb:2 product:sdm845 model:Pixel_3\n"
	if got, e := selectUSBDevice(withPhone); e != nil || got != "0123456789ABCDEF" {
		t.Fatalf("phone present: %q %v", got, e)
	}
	for _, raw := range []string{
		"", // nothing attached
		strings.Replace(bare, " device ", " unauthorized ", 1),            // not yet authorised
		"List of devices attached\nAAAA device usb:1 product:mt6890 model:Y5-210\n", // a Y5, not an MC7510
		bare + "SECOND device usb:2-1 transport_id:8\n",                    // two bare devices: ambiguous
	} {
		if _, e := selectUSBDevice(raw); e == nil {
			t.Fatal("accepted absent, unauthorized, Y5, or ambiguous device")
		}
	}
}
func TestUSBHeaderAndNormalHeader(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var requests []RPCRequest
		if err := json.NewDecoder(r.Body).Decode(&requests); err != nil {
			t.Error(err)
			return
		}
		want := "1"
		if requests[0].Params[1] == "zwrt_bsp.usb" {
			want = "0"
		}
		if r.Header.Get("Z-Mode") != want || r.Header.Get("Origin") == "" || r.Header.Get("Referer") == "" {
			t.Errorf("incorrect USB/session headers: %v", r.Header)
		}
		json.NewEncoder(w).Encode([]RPCResponse{{ID: requests[0].ID, Result: json.RawMessage(`[0,{}]`)}})
	}))
	defer server.Close()
	c := newClient(Config{Router: server.URL, Timeout: 1})
	c.token = "test-session"
	for _, object := range []string{"zwrt_bsp.usb", "zwrt_zte_mdm.api"} {
		if _, e := c.call(object, "test", nil); e != nil {
			t.Fatal(e)
		}
	}
}
func TestBootstrapPayloadAndLANOnlyService(t *testing.T) {
	b, e := mcBootstrap.ReadFile("bootstrap/dropbear")
	if e != nil {
		t.Fatal(e)
	}
	if fmt.Sprintf("%x", sha256.Sum256(b)) != "6dc9fe73441f7db4fcb8b64ff231a9e1eca20d620b246a9bca78999cc9be0585" {
		t.Fatal("wrong proven binary")
	}
	for _, name := range []string{"dropbear", "sftp-server"} {
		b, e := mcBootstrap.ReadFile("bootstrap/" + name)
		if e != nil || len(b) < 64 || string(b[:4]) != "\x7fELF" || b[4] != 2 || b[18] != 183 {
			t.Fatalf("not an aarch64 payload: %s", name)
		}
	}
	script := mcInitScript("192.168.254.1")
	for _, want := range []string{"-s -g -j -k", "-r /etc/dropbear/mc7510_host_rsa", "-p 192.168.254.1:2222"} {
		if !strings.Contains(script, want) {
			t.Fatalf("missing service restriction %s", want)
		}
	}
}
func TestUSBConfigPreservesLoginAndPermissions(t *testing.T) {
	path := filepath.Join(t.TempDir(), "config.json")
	if e := os.WriteFile(path, []byte(`{"router":"http://192.168.254.1","password":"test-only"}`), 0600); e != nil {
		t.Fatal(e)
	}
	d := &driver{cfgPath: path}
	cfg := Config{SSHHost: "root@192.168.254.1", SSHIdentity: "key", SSHKnownHosts: "known", SSHPort: 2222, SSHLegacyRSA: true}
	if e := d.saveUSBConfig(cfg); e != nil {
		t.Fatal(e)
	}
	got, e := loadConfig(path)
	if e != nil || got.Password != "test-only" || got.SSHPort != 2222 || !got.SSHLegacyRSA {
		t.Fatal("lost connection/login settings", e)
	}
	st, _ := os.Stat(path)
	if st.Mode().Perm() != 0600 {
		t.Fatal("credentials are not private")
	}
	args := strings.Join(sshArgs(got, "id -u", 8), " ")
	for _, want := range []string{"StrictHostKeyChecking=yes", "UserKnownHostsFile=known", "-p 2222", "IdentitiesOnly=yes", "PubkeyAcceptedAlgorithms=+ssh-rsa"} {
		if !strings.Contains(args, want) {
			t.Fatal(want)
		}
	}
}
func TestInstallerRequiresExplicitPOSTAndInstall(t *testing.T) {
	d := &driver{}
	if _, e := d.apiUSBStart(httptest.NewRequest("GET", "/", nil)); e == nil {
		t.Fatal("GET started installation")
	}
	if _, e := d.apiUSBReboot(httptest.NewRequest("POST", "/", nil)); e == nil {
		t.Fatal("reboot before installation")
	}
	if _, e := d.apiInstallSFTP(httptest.NewRequest("GET", "/", nil)); e == nil {
		t.Fatal("GET installed SFTP")
	}
}
func TestStartupCapsDoNotReadSSHFiles(t *testing.T) {
	cfg := fakeSSH(t, "offline")
	d := &driver{cfg: cfg}
	d.Caps(false)
	if _, e := os.Stat(os.Getenv("MODEMCTL_TEST_LOG")); !os.IsNotExist(e) {
		t.Fatal("startup spawned SSH")
	}
}
func TestReadATWebSequentialAndExplicitTransport(t *testing.T) {
	calls := 0
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var requests []RPCRequest
		json.NewDecoder(r.Body).Decode(&requests)
		if len(requests) != 1 {
			t.Errorf("AT requests must be sequential, got %d", len(requests))
		}
		calls++
		json.NewEncoder(w).Encode([]RPCResponse{{ID: requests[0].ID, Result: json.RawMessage(`[0,{"at_cmd_result":"OK\r\n"}]`)}})
	}))
	defer server.Close()
	cfg := Config{Router: server.URL, Timeout: 1, SSHHost: ""}
	c := newClient(cfg)
	c.token = "test-session"
	d := &driver{cfg: cfg, client: c}
	if _, e := readATWebBatch(c, cfg, Globals{}, "AT+EPBSE?", "AT+EPBSEH?"); e != nil {
		t.Fatal(e)
	}
	if calls != 2 {
		t.Fatalf("calls=%d", calls)
	}
	for _, mode := range []string{"auto", "web"} {
		_, source, e := d.readDetailTransport("AT+EDMFAPP=6,4", mode)
		if e != nil || source != "web" {
			t.Fatalf("%s %s %v", mode, source, e)
		}
	}
	if _, e := d.DetailWithTransport("arbitrary"); e == nil {
		t.Fatal("accepted invalid transport")
	}
}
