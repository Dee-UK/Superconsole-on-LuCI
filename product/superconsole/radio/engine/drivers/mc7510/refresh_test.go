//go:build operatortool

package mc7510

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestSnapshotReorderedAndOptionalUnavailable(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var req []RPCRequest
		json.NewDecoder(r.Body).Decode(&req)
		out := []RPCResponse{
			{ID: req[2].ID, Error: &RPCError{Code: -32000, Message: "Object not found"}},
			{ID: req[1].ID, Result: json.RawMessage(`[0,{"opms_wan_mode":"LTE"}]`)},
			{ID: req[0].ID, Result: json.RawMessage(`[0,{"network_type":"LTE"}]`)},
		}
		json.NewEncoder(w).Encode(out)
	}))
	defer server.Close()
	c := newClient(Config{Router: server.URL, Timeout: 1})
	got, err := c.snapshot()
	if err != nil {
		t.Fatal(err)
	}
	if got.Network["network_type"] != "LTE" || got.Router["opms_wan_mode"] != "LTE" || len(got.Warnings) != 1 {
		t.Fatalf("%+v", got)
	}
}
func TestSnapshotTransientNetworkRecovery(t *testing.T) {
	calls := 0
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls++
		var req []RPCRequest
		json.NewDecoder(r.Body).Decode(&req)
		out := make([]RPCResponse, len(req))
		for i, q := range req {
			out[i] = RPCResponse{ID: q.ID, Result: json.RawMessage(`[0,{}]`)}
		}
		if calls == 1 {
			out[0].Error = &RPCError{Code: -32000, Message: "Object not found"}
		}
		json.NewEncoder(w).Encode(out)
	}))
	defer server.Close()
	c := newClient(Config{Router: server.URL, Timeout: 1})
	if _, err := c.snapshot(); err != nil || calls != 2 {
		t.Fatalf("calls=%d err=%v", calls, err)
	}
}
func TestSnapshotDoesNotHideRadioError(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var req []RPCRequest
		json.NewDecoder(r.Body).Decode(&req)
		out := make([]RPCResponse, len(req))
		for i, q := range req {
			out[i] = RPCResponse{ID: q.ID, Result: json.RawMessage(`[0,{}]`)}
		}
		out[0].Error = &RPCError{Code: -1, Message: "radio failed"}
		json.NewEncoder(w).Encode(out)
	}))
	defer server.Close()
	if _, err := newClient(Config{Router: server.URL, Timeout: 1}).snapshot(); err == nil {
		t.Fatal("radio failure hidden")
	}
}
func TestPrimaryLockMatchesServingCell(t *testing.T) {
	n := map[string]any{"lteca": "123,3,2,1300,20", "lock_lte_cell": "123,1300"}
	got := statusFromSnapshot(n, nil, endcRegistration{})
	if !got.Primary[0].Locked {
		t.Fatal("matching lock not marked")
	}
	n["lock_lte_cell"] = "124,1300"
	got = statusFromSnapshot(n, nil, endcRegistration{})
	if got.Primary[0].Locked {
		t.Fatal("different cell marked locked")
	}
}

// P35 reports its active NR band in wan_active_band; that is not an LTE anchor.
func TestStatusP35StandaloneN28(t *testing.T) {
	for _, staleLTE := range []string{"", "111,20,2,6400,20"} {
		n := map[string]any{
			"network_type": "SA", "wan_active_band": "n28", "lteca": staleLTE,
			"nr5g_action_band": "n28", "nr5g_action_channel": "152690", "nr5g_pci": "585", "nr5g_bandwidth": "10",
			"nr5g_cell_id": "400163331", "lock_nr_cell": "585,152690,28",
		}
		got := statusFromSnapshot(n, nil, endcRegistration{})
		if got.Mode != "SA" || got.Primary[0].Connected || !got.Primary[1].Connected || got.Primary[1].Band != "N28" {
			t.Fatalf("SA rendered incorrectly: %+v", got)
		}
		if len(got.Carriers) != 1 || got.Carriers[0].Role != "NR_PCC" || got.Primary[1].Locked {
			t.Fatalf("stale LTE carrier or NSA lock presented as SA lock: %+v", got)
		}
	}
}

func TestStatusNRBandDoesNotInventLTE(t *testing.T) {
	n := map[string]any{"wan_active_band": "n28", "nr5g_action_band": "n28", "nr5g_action_channel": "152690"}
	got := statusFromSnapshot(n, nil, endcRegistration{})
	if got.Mode != "SA" || got.Primary[0].Connected {
		t.Fatalf("NR band treated as LTE: %+v", got)
	}
	n = map[string]any{"network_type": "LTE", "wan_active_band": "LTE BAND 20"}
	got = statusFromSnapshot(n, nil, endcRegistration{})
	if got.Mode != "LTE" || !got.Primary[0].Connected || got.Primary[0].Band != "B20" {
		t.Fatalf("LTE fallback lost: %+v", got)
	}
}
