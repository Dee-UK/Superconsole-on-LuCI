//go:build operatortool

package mc7510

import (
	"crypto/rand"
	"crypto/rsa"
	"crypto/x509"
	"encoding/json"
	"encoding/pem"
	"net/http"
	"net/http/httptest"
	"net/url"
	"path/filepath"
	"testing"
)

func TestPublicStatusIgnoresExpiredSession(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var req []RPCRequest
		json.NewDecoder(r.Body).Decode(&req)
		var out []RPCResponse
		for _, q := range req {
			if q.Params[0] != zeroSession || r.Header.Get("Cookie") != "" || r.Header.Get("Z-Mode") != "0" {
				t.Errorf("expired authentication leaked into public read")
			}
			out = append(out, RPCResponse{ID: q.ID, Result: json.RawMessage(`[0,{"network_type":"LTE"}]`)})
		}
		json.NewEncoder(w).Encode(out)
	}))
	defer server.Close()
	c := newClient(Config{Router: server.URL, Timeout: 1})
	c.token = "expired-token"
	u, _ := url.Parse(server.URL)
	c.http.Jar.SetCookies(u, []*http.Cookie{{Name: "expired", Value: "yes"}})
	for i := 0; i < 2; i++ {
		if _, e := c.snapshot(); e != nil {
			t.Fatal(e)
		}
		if _, e := c.networkInfo(); e != nil {
			t.Fatal(e)
		}
	}
	if c.token != "expired-token" {
		t.Fatal("public read mutated protected session")
	}
}
func TestFreshSessionCanExpireAndReauthenticate(t *testing.T) {
	key, e := rsa.GenerateKey(rand.Reader, 2048)
	if e != nil {
		t.Fatal(e)
	}
	der, _ := x509.MarshalPKIXPublicKey(&key.PublicKey)
	public := string(pem.EncodeToMemory(&pem.Block{Type: "PUBLIC KEY", Bytes: der}))
	logins := 0
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var req []RPCRequest
		json.NewDecoder(r.Body).Decode(&req)
		q := req[0]
		if r.Header.Get("Cookie") != "" {
			t.Error("stale cookie survived fresh login")
		}
		obj := map[string]any{"result": "0"}
		switch q.Params[2] {
		case "web_login_info":
			obj = map[string]any{"zte_web_sault": "test-salt"}
		case "web_login":
			logins++
			obj["ubus_rpc_session"] = "renewed"
		case "web_crt_get":
			obj["result"] = public
		}
		raw, _ := json.Marshal([]any{0, obj})
		json.NewEncoder(w).Encode([]RPCResponse{{ID: q.ID, Result: raw}})
	}))
	defer server.Close()
	cfg := Config{Router: server.URL, Timeout: 1, Password: "test-password", SessionCache: filepath.Join(t.TempDir(), "session")}
	c := newClient(cfg)
	c.token = "expired"
	c.cachedSession = false
	u, _ := url.Parse(server.URL)
	c.http.Jar.SetCookies(u, []*http.Cookie{{Name: "expired", Value: "yes"}})
	calls := 0
	result, e := withAuthRetry(c, cfg, Globals{}, func() (string, error) {
		calls++
		if c.token != "renewed" {
			return "", &RPCErrorForTest{}
		}
		return "recovered", nil
	})
	if e != nil || result != "recovered" || calls != 2 || logins != 1 {
		t.Fatalf("%s %v calls=%d logins=%d", result, e, calls, logins)
	}
}

type RPCErrorForTest struct{}

func (*RPCErrorForTest) Error() string { return "RPC -32002: Access denied" }
func TestATWriteNeverFallsBackAfterSSHFailure(t *testing.T) {
	cfg := fakeSSH(t, "offline")
	calls := 0
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls++
		var q []RPCRequest
		json.NewDecoder(r.Body).Decode(&q)
		json.NewEncoder(w).Encode([]RPCResponse{{ID: q[0].ID, Result: json.RawMessage(`[0,{"at_cmd_result":"OK\r\n"}]`)}})
	}))
	defer server.Close()
	cfg.Router = server.URL
	cfg.Timeout = 1
	c := newClient(cfg)
	c.token = "valid"
	if _, _, e := executeAT(c, cfg, Globals{}, "AT+CFUN=1", "auto", false); e == nil {
		t.Fatal("expected SSH failure")
	}
	if calls != 0 {
		t.Fatal("possibly executed write was replayed through web")
	}
	if _, source, e := executeAT(c, cfg, Globals{}, "ATI", "auto", true); e != nil || source != "web" || calls != 1 {
		t.Fatalf("read fallback: %s %v count=%d", source, e, calls)
	}
}
