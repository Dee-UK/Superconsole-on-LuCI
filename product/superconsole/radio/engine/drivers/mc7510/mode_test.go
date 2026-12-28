//go:build operatortool

package mc7510

import (
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

func TestVerifyRadioMode(t *testing.T) {
	for _, tc := range []struct {
		name      string
		reads     []map[string]any
		readError error
		wantError bool
	}{
		{name: "confirmed LTE", reads: []map[string]any{{"net_select": "Only_LTE", "network_type": "LTE"}}},
		{name: "LTE without service", reads: []map[string]any{{"net_select": "Only_LTE", "network_type": "NO SERVICE"}}},
		{name: "acknowledged but unchanged", reads: []map[string]any{{"net_select": "WL_AND_5G", "network_type": "SA"}}, wantError: true},
		{name: "missing readback", reads: []map[string]any{{}}, wantError: true},
		{name: "SA bearer persists", reads: []map[string]any{{"net_select": "Only_LTE", "network_type": "SA"}}, wantError: true},
		{name: "NSA bearer persists", reads: []map[string]any{{"net_select": "Only_LTE", "network_type": "ENDC"}}, wantError: true},
		{name: "temporary stale bearer", reads: []map[string]any{{"net_select": "Only_LTE", "network_type": "SA"}, {"net_select": "Only_LTE", "network_type": "LTE"}}},
		{name: "read fails", readError: errors.New("unreachable"), wantError: true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			calls := 0
			err := verifyRadioMode("Only_LTE", func() (map[string]any, error) {
				i := calls
				calls++
				if tc.readError != nil {
					return nil, tc.readError
				}
				if i >= len(tc.reads) {
					i = len(tc.reads) - 1
				}
				return tc.reads[i], nil
			}, func(time.Duration) {})
			if (err != nil) != tc.wantError {
				t.Fatalf("err=%v", err)
			}
			if tc.wantError && calls != 20 {
				t.Fatalf("did not exhaust bounded readback attempts: %d", calls)
			}
			if tc.name == "temporary stale bearer" && calls != 2 {
				t.Fatalf("accepted stale SA: calls=%d", calls)
			}
		})
	}
}

func TestModeChangeReadsBackAfterEmptyAcknowledgement(t *testing.T) {
	writes, reads := 0, 0
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var req []RPCRequest
		if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
			t.Error(err)
			return
		}
		out := make([]RPCResponse, len(req))
		for i, q := range req {
			raw := json.RawMessage(`[0]`)
			switch q.Params[2] {
			case "nwinfo_set_netselect":
				writes++
			case "nwinfo_get_netinfo":
				reads++
				raw = json.RawMessage(`[0,{"net_select":"Only_LTE","network_type":"LTE"}]`)
			default:
				t.Errorf("unexpected RPC %v", q.Params[2])
			}
			out[i] = RPCResponse{ID: q.ID, Result: raw}
		}
		json.NewEncoder(w).Encode(out)
	}))
	defer server.Close()
	cfg := Config{Router: server.URL, Timeout: 1}
	c := newClient(cfg)
	c.token = "cached-admin"
	_, err := executeChange(c, cfg, Globals{}, callSpec{"zte_nwinfo_api", "nwinfo_set_netselect", map[string]any{"net_select": "Only_LTE"}})
	if err != nil || writes != 1 || reads != 1 {
		t.Fatalf("writes=%d reads=%d err=%v", writes, reads, err)
	}
}

func TestModeChangeRejectsFirmwareFailure(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var req []RPCRequest
		json.NewDecoder(r.Body).Decode(&req)
		if req[0].Params[2] != "nwinfo_set_netselect" {
			t.Error("read after explicit rejection")
		}
		json.NewEncoder(w).Encode([]RPCResponse{{ID: req[0].ID, Result: json.RawMessage(`[0,{"result":"1"}]`)}})
	}))
	defer server.Close()
	cfg := Config{Router: server.URL, Timeout: 1}
	c := newClient(cfg)
	c.token = "cached-admin"
	_, err := executeChange(c, cfg, Globals{}, callSpec{"zte_nwinfo_api", "nwinfo_set_netselect", map[string]any{"net_select": "Only_LTE"}})
	if err == nil || !strings.Contains(err.Error(), "rejected") {
		t.Fatalf("err=%v", err)
	}
}
