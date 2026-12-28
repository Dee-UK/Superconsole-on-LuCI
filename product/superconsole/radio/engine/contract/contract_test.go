package contract

import (
	"bytes"
	"encoding/json"
	"os"
	"strings"
	"testing"

	"modemctl/mtkphy"
)

func ip(v int) *int { return &v }

func decode(t *testing.T, name string, into any) {
	t.Helper()
	raw, err := os.ReadFile("../../contract/examples/" + name)
	if err != nil {
		t.Fatal(err)
	}
	d := json.NewDecoder(bytes.NewReader(raw))
	d.DisallowUnknownFields()
	if err := d.Decode(into); err != nil {
		t.Fatalf("%s: %v", name, err)
	}
}

// Carrier records shaped like live reports, with invented PCIs and channels. The PCC
// has zero downlink TBS, which is its usual idle state.
const sample = `+EDMFAPP: 6,4,7,3,0
+EDMFAPP: 6,4,"LTE PCC",1,100,200,4,4,2,1,1,4,0,2,0,26,-18,4,1,13,0,67,255,255,255,255,0,0,11,3
+EDMFAPP: 6,4,"LTE SCC 1",1,1,32,101,10000,5,5,2,1,3,4,16,48,14,0,-50,4,1,19,25,0,255,255,255,255,0,0,0,3
+EDMFAPP: 6,4,"LTE SCC 2",2,0,3,102,1300,5,255,1,255,4,255,4,255,20,255,255,4,0,255,0,0,255,255,255,255,0,0,-255,3
OK
`

func TestIdleCarriersAreNeverCalledInactive(t *testing.T) {
	report, err := mtkphy.ParseCarrierReport(sample)
	if err != nil {
		t.Fatal(err)
	}
	if len(report.Carriers) != 3 {
		t.Fatalf("got %d carriers", len(report.Carriers))
	}
	pcc, scc1, scc2 := report.Carriers[0], report.Carriers[1], report.Carriers[2]

	// The primary is plainly in use with zero downlink TBS; only its uplink shows data.
	if a := ActivationFrom(true, pcc.StatusCode, "EDMFAPP 6,4"); a.State != ActivationPrimary {
		t.Fatalf("PCC activation %q", a.State)
	}

	// Status 1 with data: scheduling is seen whatever the modem's status says.
	s := SchedulingFrom(true, scc1.DLTBS, scc1.ULTBS, mtkphy.DownlinkOnly(scc1.RAT, scc1.Band))
	if a := ActivationFrom(false, scc1.StatusCode, "EDMFAPP 6,4"); a.State != ActivationReported || *a.Code != 1 || s.State != SchedulingObserved {
		t.Fatalf("status 1 with TBS: %+v, %q", a, s.State)
	}
	if s.UplinkTBS != nil {
		t.Fatal("B32 has no uplink, so its uplink value must be null")
	}

	// Status 2 without data: reported by the modem, and merely not observed in this sample.
	s = SchedulingFrom(true, scc2.DLTBS, scc2.ULTBS, mtkphy.DownlinkOnly(scc2.RAT, scc2.Band))
	if a := ActivationFrom(false, scc2.StatusCode, "EDMFAPP 6,4"); a.State != ActivationReported || *a.Code != 2 || s.State != SchedulingNotObserved {
		t.Fatalf("status 2 without TBS: %+v, %q", a, s.State)
	}
}

func TestNoPHYSampleMeansUnknown(t *testing.T) {
	if s := SchedulingFrom(false, ip(5), ip(5), false); s.State != SchedulingUnknown || s.DownlinkTBS != nil {
		t.Fatalf("%+v", s)
	}
	if a := ActivationFrom(false, ip(0), "EDMFAPP 6,4"); a.State != ActivationReported || *a.Code != 0 {
		t.Fatalf("every code is passed through unnamed: %+v", a)
	}
	if a := ActivationFrom(false, nil, "EDMFAPP 6,4"); a.State != ActivationUnknown {
		t.Fatalf("no report: %+v", a)
	}
}

func TestHeaderOnlyReportIsValid(t *testing.T) {
	report, err := mtkphy.ParseCarrierReport("+EDMFAPP: 6,4,255,0,0\r\nOK\r\n")
	if err != nil || len(report.Carriers) != 0 {
		t.Fatalf("%v, %d carriers", err, len(report.Carriers))
	}
}

// The contract must have no way to say a carrier is off.
func TestNoInactiveValueExists(t *testing.T) {
	src, err := os.ReadFile("contract.go")
	if err != nil {
		t.Fatal(err)
	}
	for _, line := range strings.Split(string(src), "\n") {
		if strings.Contains(line, `= "`) && strings.Contains(strings.ToLower(line), "inactive") {
			t.Fatalf("contract value: %s", line)
		}
	}
	bad := Status{Connection: "registered", PHYSampled: true, Carriers: []Carrier{{Role: "LTE SCC 1",
		Activation: Activation{State: "inactive"}, Scheduling: Scheduling{State: SchedulingNotObserved}}}}
	if bad.Validate() == nil {
		t.Fatal("Validate accepted an inactive carrier")
	}
}

func TestSchedulingNeedsAPHYSample(t *testing.T) {
	bad := Status{Connection: "registered", Carriers: []Carrier{{Role: "LTE SCC 1",
		Activation: Activation{State: ActivationUnknown}, Scheduling: Scheduling{State: SchedulingNotObserved}}}}
	if bad.Validate() == nil {
		t.Fatal("a summary-only status must not claim scheduling")
	}
}

func TestLockWithoutReadbackCanOnlyBeUnverifiable(t *testing.T) {
	bad := Locks{Slots: []LockSlot{{ID: "nr_sa", Readable: false, State: LockServingMatches}}}
	if bad.Validate() == nil {
		t.Fatal("an unreadable slot claimed a verified state")
	}
}

func TestExamples(t *testing.T) {
	var status Status
	decode(t, "status-lte-ca.json", &status)
	if err := status.Validate(); err != nil {
		t.Fatal(err)
	}
	var bands Bands
	decode(t, "bands-mc7510.json", &bands)
	ids := map[string]bool{}
	for _, g := range bands.Groups {
		ids[g.ID] = true
	}
	if !ids["lte"] || !ids["nr_sa"] || !ids["nr_nsa"] {
		t.Fatalf("MC7510 band groups: %v", ids)
	}
	var locks Locks
	decode(t, "locks-mc7510.json", &locks)
	if err := locks.Validate(); err != nil {
		t.Fatal(err)
	}
	var mode Mode
	decode(t, "mode-mc7510.json", &mode)
	var plan Plan
	decode(t, "plan-bands.json", &plan)
	var job Job
	decode(t, "job-finished.json", &job)
	if job.Result == nil || job.Result.Result != ResultAcknowledged {
		t.Fatalf("%+v", job.Result)
	}
}

func TestRegistrationDenial(t *testing.T) {
	code := 6
	s := Status{Connection: "denied", RegistrationDenialCode: &code, RegistrationDenialReason: "Network not allowed"}
	if err := s.Validate(); err != nil {
		t.Fatal(err)
	}
	s.Connection = "registered"
	if s.Validate() == nil {
		t.Fatal("retained stale denial after registration")
	}
}
