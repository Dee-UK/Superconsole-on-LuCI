package sim

import "testing"

func TestScenarioVerdicts(t *testing.T) {
	want := map[string]struct {
		useful       *bool
		contributing int
		rfValidated  int
	}{
		"lte-ca-b32-sdl-invalid-rf-scheduled": {ptr(true), 3, 1},
		"lte-ca-scc-not-contributing":         {ptr(false), 1, 1},
		"nsa-traffic-evidenced-no-phy":        {ptr(true), 1, 0},
		"sa-4rx-mimo":                         {ptr(false), 1, 0},
		"no-service":                          {ptr(false), 0, 0},
	}
	got := Scenarios()
	if len(got) != len(want) {
		t.Fatalf("scenarios %v", Names())
	}
	for name, w := range want {
		a := got[name].Aggregation
		if a.UsefulAggregation == nil || *a.UsefulAggregation != *w.useful || a.ContributingCount != w.contributing || a.RFValidatedCount != w.rfValidated {
			t.Errorf("%s: %+v, want %+v", name, a, w)
		}
	}
	if n := len(got["sa-4rx-mimo"].Carriers[0].RF.RXPaths); n != 4 {
		t.Errorf("sa-4rx-mimo has %d RX paths", n)
	}
}

func ptr(b bool) *bool { return &b }
