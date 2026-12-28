//go:build operatortool

package mc7510

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestSnapshotUsesOwnedSystemStatusWithoutRouterPolicy(t *testing.T) {
	seen := false
	s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var requests []RPCRequest
		json.NewDecoder(r.Body).Decode(&requests)
		out := []RPCResponse{}
		for _, q := range requests {
			object, _ := q.Params[1].(string)
			method, _ := q.Params[2].(string)
			if object == "zwrt_router.api" {
				t.Error("vendor router queried")
			}
			value := json.RawMessage(`[0,{}]`)
			if object == "superconsole.mc7510.system" {
				if method != "status" {
					t.Error("unexpected method")
				}
				seen = true
				value = json.RawMessage(`[0,{"schema":1,"owner":"OpenWrt","opms_wan_mode":"3"}]`)
			}
			out = append(out, RPCResponse{ID: q.ID, Result: value})
		}
		json.NewEncoder(w).Encode(out)
	}))
	defer s.Close()
	c := newClient(Config{Router: s.URL, Timeout: 1})
	snap, e := c.snapshotOnce()
	if e != nil || !seen || first(snap.Router, "opms_wan_mode") != "3" {
		t.Fatal("owned status missing", e)
	}
}
