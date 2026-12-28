//go:build operatortool

package mc7510

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestAntennaDeveloperAuthorization(t *testing.T) {
	for _, tc := range []struct {
		name               string
		authorized, reject bool
	}{
		{"cached admin session", false, false}, {"already authorized", true, false}, {"password rejected", false, true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			unlocked := tc.authorized
			logins, reads, writes := 0, 0, 0
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				var req []RPCRequest
				if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
					t.Error(err)
					return
				}
				q := req[0]
				obj := map[string]any{"result": "0"}
				switch q.Params[2] {
				case "web_info":
					obj["developer_option_loginfo"] = "0"
					if unlocked {
						obj["developer_option_loginfo"] = "1"
					}
				case "web_login_info":
					obj["zte_web_sault"] = "test-salt"
				case "web_developer_option_login":
					logins++
					args := q.Params[3].(map[string]any)
					if value(args, "password") != loginHash("saved-admin-password", "test-salt") {
						t.Error("did not hash the saved admin password with the current salt")
					}
					if tc.reject {
						obj["result"] = "1"
					} else {
						unlocked = true
					}
				case "get":
					reads++
					if !unlocked {
						t.Error("read before developer authorization")
					}
					obj["values"] = map[string]any{"odu_as_mode": "auto"}
				case "nwinfo_set_odu_as_mode":
					writes++
					if !unlocked {
						t.Error("write before developer authorization")
					}
				default:
					t.Errorf("unexpected RPC method %v", q.Params[2])
				}
				raw, _ := json.Marshal([]any{0, obj})
				json.NewEncoder(w).Encode([]RPCResponse{{ID: q.ID, Result: raw}})
			}))
			defer server.Close()
			cfg := Config{Router: server.URL, Timeout: 1, Password: "saved-admin-password"}
			c := newClient(cfg)
			c.token = "cached-admin"
			c.cachedSession = true
			_, _, err := readAntennaMode(c, cfg, Globals{})
			if tc.reject {
				if err == nil || reads != 0 {
					t.Fatal("rejected login reached antenna read")
				}
				return
			}
			if err != nil {
				t.Fatal(err)
			}
			if _, err = executeChange(c, cfg, Globals{}, callSpec{"zte_nwinfo_api", "nwinfo_set_odu_as_mode", map[string]any{"odu_as_mode": "auto"}}); err != nil {
				t.Fatal(err)
			}
			expected := 1
			if tc.authorized {
				expected = 0
			}
			if logins != expected || reads != 1 || writes != 1 {
				t.Fatalf("logins=%d reads=%d writes=%d", logins, reads, writes)
			}
		})
	}
}
