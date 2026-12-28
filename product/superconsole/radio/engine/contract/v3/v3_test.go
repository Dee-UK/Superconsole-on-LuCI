package v3_test

import (
	"encoding/json"
	"os"
	"testing"

	v2 "modemctl/contract"
	v3 "modemctl/contract/v3"
)

func loadV2(t *testing.T) v2.Status {
	raw, err := os.ReadFile("../../../contract/examples/status-lte-ca.json")
	if err != nil {
		t.Fatal(err)
	}
	var s v2.Status
	if err := json.Unmarshal(raw, &s); err != nil {
		t.Fatal(err)
	}
	return s
}

// The v2 LTE CA example: PCC not scheduled, B32 SCC scheduled, B3 SCC not scheduled.
// v2 carries no traffic counters, so a not-scheduled carrier is unknown, not "not
// contributing", and useful aggregation rests on the B32 scheduling evidence.
func TestFromV2Verdicts(t *testing.T) {
	s := v3.FromV2(loadV2(t))
	if s.RATMode != "LTE" || len(s.Carriers) != 3 {
		t.Fatalf("mode %s carriers %d", s.RATMode, len(s.Carriers))
	}
	want := []struct{ role, band, duplex, contribution string }{
		{"pcc", "B1", "FDD", "unknown"}, {"scc", "B32", "SDL", "evidenced"}, {"scc", "B3", "FDD", "unknown"}}
	for i, w := range want {
		c := s.Carriers[i]
		if c.Role != w.role || c.Band != w.band || c.Duplex != w.duplex || c.Contribution.State != w.contribution {
			t.Errorf("carrier %d = %s %s %s %s, want %v", i, c.Role, c.Band, c.Duplex, c.Contribution.State, w)
		}
		if c.Traffic.State != "unknown" {
			t.Errorf("carrier %d: traffic must stay unknown from v2", i)
		}
	}
	a := s.Aggregation
	if a.UsefulAggregation == nil || !*a.UsefulAggregation || a.ContributingCount != 1 || a.RFValidatedCount != 2 ||
		len(a.Basis) != 1 || a.Basis[0] != "scheduling" || a.ConfiguredCount != 3 {
		t.Errorf("aggregation %+v", a)
	}
	if a.ConfiguredMHz == nil || *a.ConfiguredMHz.DL.Value != 55 || *a.ContributingMHz.DL.Value != 20 {
		t.Errorf("v2 bandwidth summary lost: %+v %+v", a.ConfiguredMHz, a.ContributingMHz)
	}
	b32 := s.Carriers[1]
	if b32.Bandwidth.UL.Validity != v3.Unsupported || b32.Channel.UL != nil || b32.Scheduling.UplinkTBS.Validity != v3.Unsupported {
		t.Errorf("SDL carrier must have no uplink: %+v %+v", b32.Bandwidth.UL, b32.Channel)
	}
	if b32.Activation.Code == nil || *b32.Activation.Code != 1 || b32.Activation.Source != "EDMFAPP 6,4" {
		t.Errorf("activation not preserved: %+v", b32.Activation)
	}
}

func TestMissingIsNeverZero(t *testing.T) {
	m := v3.Reported(nil, "dBm", "x", 1)
	if m.Value != nil || m.Validity != v3.Unavailable {
		t.Fatalf("%+v", m)
	}
	b, _ := json.Marshal(m)
	if string(b) != `{"value":null,"unit":"dBm","validity":"unavailable"}` {
		t.Fatalf("%s", b)
	}
}

func carrier(role, sched, traffic string, rfValid bool) v3.Carrier {
	c := v3.Carrier{Role: role, RAT: "LTE", Band: "B3", Duplex: "FDD",
		Configuration: v3.State{State: "configured"}, Activation: v3.Activation{State: "reported"},
		Scheduling: v3.Scheduling{State: sched}, Traffic: v3.Traffic{State: traffic}}
	if rfValid {
		v := -90.0
		c.RF.RSRP = v3.Reported(&v, "dBm", "x", 1)
	} else {
		c.RF.RSRP = &v3.Measurement{Unit: "dBm", Validity: v3.Invalid}
	}
	return c
}

// R1/R2 table, mirroring product/superconsole/api/tests/semantics.py.
func TestUsefulAggregationRules(t *testing.T) {
	tr, fa := true, false
	cases := []struct {
		name string
		scc  []v3.Carrier
		want *bool
	}{
		{"no secondary", nil, &fa},
		{"invalid RF but scheduled", []v3.Carrier{carrier("scc", "observed", "unknown", false)}, &tr},
		{"invalid RF but traffic evidenced", []v3.Carrier{carrier("scc", "unknown", "evidenced", false)}, &tr},
		{"valid RF, no evidence either way", []v3.Carrier{carrier("scc", "unknown", "unknown", true)}, nil},
		{"valid RF, explicitly idle", []v3.Carrier{carrier("scc", "not_observed", "not_evidenced", true)}, &fa},
		{"one idle one scheduled", []v3.Carrier{carrier("scc", "not_observed", "not_evidenced", true), carrier("scc", "observed", "unknown", false)}, &tr},
	}
	for _, c := range cases {
		s := v3.Status{Carriers: append([]v3.Carrier{carrier("pcc", "observed", "unknown", true)}, c.scc...)}
		v3.Finalise(&s)
		got := s.Aggregation.UsefulAggregation
		if (got == nil) != (c.want == nil) || (got != nil && *got != *c.want) {
			t.Errorf("%s: useful_aggregation %v, want %v", c.name, got, c.want)
		}
	}
}
