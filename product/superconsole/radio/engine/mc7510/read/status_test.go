package read

import (
	"errors"
	"testing"

	"modemctl/contract"
)

// PCIs and channels are invented; the shapes are those of live replies.
const (
	lteca    = "100,1,24725,200,15.0;101,32,2,10000,20.0;102,3,2,1300,20.0;"
	ltecasig = "-86.0, -11.0,19.0,-72.0,0,2;-82.0, -13.0,20.0,-72.0,0,2;"
	phy      = `+EDMFAPP: 6,4,7,3,0
+EDMFAPP: 6,4,"LTE PCC",1,100,200,4,4,2,1,1,4,0,2,0,26,-18,4,1,13,0,67,255,255,255,255,0,0,11,3
+EDMFAPP: 6,4,"LTE SCC 2",1,0,3,102,1300,5,255,1,255,4,255,4,255,20,255,255,4,0,255,0,0,255,255,255,255,0,0,-255,3
+EDMFAPP: 6,4,"LTE SCC 1",2,1,32,101,10000,5,5,2,1,3,4,16,48,14,0,-50,4,1,19,25,0,255,255,255,255,0,0,0,3
OK
`
)

type fake struct {
	netinfo     map[string]any
	callErr     error
	at          map[string]string
	atErr       error
	identity    string
	identityErr error
	sent        []string
	calls       map[string]map[string]any
}

func (f *fake) Call(object, method string, args ...string) (map[string]any, error) {
	if r, ok := f.calls[object+"."+method]; ok {
		return r, nil
	}
	return f.netinfo, f.callErr
}
func (f *fake) BasebandIdentity() (string, error) { return f.identity, f.identityErr }

func (f *fake) Query(c string) (string, error) { return f.Read(c) }
func (f *fake) Read(c string) (string, error) {
	f.sent = append(f.sent, c)
	if f.atErr != nil {
		return "", f.atErr
	}
	if r, ok := f.at[c]; ok {
		return r, nil
	}
	return "", errors.New("no reply")
}

func live() *fake {
	return &fake{netinfo: map[string]any{"network_type": "LTE", "wan_active_band": "LTE BAND 1", "wan_active_channel": 200.0, "lte_pci": 100.0,
		"lte_rsrp": -87.0, "lte_rsrq": -8.0, "lte_snr": "24.0", "nr5g_rsrp": -108.0, "lteca": lteca, "ltecasig": ltecasig},
		at: map[string]string{"AT+EDMFAPP=6,4": phy}}
}

func carrier(t *testing.T, s contract.Status, role string) contract.Carrier {
	t.Helper()
	for _, c := range s.Carriers {
		if c.Role == role {
			return c
		}
	}
	t.Fatalf("no %s in %+v", role, s.Carriers)
	return contract.Carrier{}
}

func TestEvidenceIsJoinedByIdentityNotOrder(t *testing.T) {
	s, err := Status(live(), 1000)
	if err != nil {
		t.Fatal(err)
	}
	if err := s.Validate(); err != nil {
		t.Fatal(err)
	}
	if s.Mode != "LTE" || s.Connection != "registered" || !s.PHYSampled || len(s.Carriers) != 3 {
		t.Fatalf("%+v", s)
	}
	// EDMFAPP calls B3 "SCC 2" and lists it first; netinfo calls it SCC 2 and lists it last.
	b32 := carrier(t, s, "LTE SCC 1")
	if b32.Band != "B32" || *b32.Activation.Code != 2 || b32.Scheduling.State != contract.SchedulingObserved {
		t.Fatalf("B32: %+v", b32)
	}
	if b32.RSRP == nil || *b32.RSRP != -86 {
		t.Fatalf("B32 signal comes from ltecasig: %+v", b32)
	}
	if b3 := carrier(t, s, "LTE SCC 2"); b3.Band != "B3" || *b3.Activation.Code != 1 || b3.Scheduling.State != contract.SchedulingNotObserved {
		t.Fatalf("B3: %+v", b3)
	}
}

func TestPrimaryWithNoDownlinkDataIsStillPrimary(t *testing.T) {
	s, _ := Status(live(), 1000)
	pcc := carrier(t, s, "LTE PCC")
	if pcc.Activation.State != contract.ActivationPrimary || pcc.Activation.Code != nil {
		t.Fatalf("%+v", pcc.Activation)
	}
	if *pcc.Scheduling.DownlinkTBS != 0 || pcc.Scheduling.State != contract.SchedulingObserved {
		t.Fatalf("its uplink data still counts: %+v", pcc.Scheduling)
	}
}

func TestDownlinkOnlyBandHasNoUplinkEvidence(t *testing.T) {
	s, _ := Status(live(), 1000)
	b32 := carrier(t, s, "LTE SCC 1")
	if b32.Scheduling.UplinkTBS != nil || b32.Scheduling.ULMbps != nil {
		t.Fatalf("%+v", b32.Scheduling)
	}
}

func TestBandwidthIsTwoNumbers(t *testing.T) {
	s, _ := Status(live(), 1000)
	if *s.Bandwidth.ConfiguredMHz != 55 || *s.Bandwidth.ScheduledMHz != 35 {
		t.Fatalf("configured %v, scheduled %v", *s.Bandwidth.ConfiguredMHz, *s.Bandwidth.ScheduledMHz)
	}
}

func TestReceivePathsReachTheirCarrier(t *testing.T) {
	f := live()
	f.at["AT+EDMFAPP=6,9"] = "+EDMFAPP: 6,9,3,0\r\n" +
		"+EDMFAPP: 6,9,\"LTE PCC RX0\",-95,0,-78,3,-19\r\n" +
		"+EDMFAPP: 6,9,\"LTE SCC 1 RX0\",-80,1,-60,20,-9\r\n" +
		"+EDMFAPP: 6,9,\"LTE SCC 1 RX1\",-81,2,-61,19,-10\r\nOK\r\n"
	s, _ := Status(f, 1000)
	if len(s.Warnings) != 0 {
		t.Fatal(s.Warnings)
	}
	// EDMFAPP's own "LTE SCC 1" is B32 here, whatever order the carriers arrive in.
	b32 := carrier(t, s, "LTE SCC 1")
	if len(b32.PHY.Paths) != 2 || b32.PHY.Paths[1].RX != 1 || *b32.PHY.Paths[1].RSRP != -81 {
		t.Fatalf("%+v", b32.PHY.Paths)
	}
	if n := len(carrier(t, s, "LTE SCC 2").PHY.Paths); n != 0 {
		t.Fatalf("B3 gained %d paths", n)
	}
}

func TestPHYSurvivesAFailedPathRead(t *testing.T) {
	s, _ := Status(live(), 1000)
	if !s.PHYSampled || len(s.Warnings) != 1 || carrier(t, s, "LTE SCC 1").PHY == nil {
		t.Fatalf("%+v", s)
	}
}

func TestFailedPHYReadLeavesFactsUnknown(t *testing.T) {
	f := live()
	f.atErr = errors.New("busy")
	s, err := Status(f, 1000)
	if err != nil {
		t.Fatal(err)
	}
	if err := s.Validate(); err != nil {
		t.Fatal(err)
	}
	if s.PHYSampled || len(s.Warnings) == 0 || len(s.Carriers) != 3 {
		t.Fatalf("%+v", s)
	}
	for _, c := range s.Carriers {
		if c.Activation.State != contract.ActivationUnknown || c.Scheduling.State != contract.SchedulingUnknown {
			t.Fatalf("%+v", c)
		}
	}
	if s.Bandwidth.ConfiguredMHz == nil || s.Bandwidth.ScheduledMHz != nil {
		t.Fatalf("%+v", s.Bandwidth)
	}
	if len(f.sent) != 1 {
		t.Fatalf("no second read after the first failed: %v", f.sent)
	}
}

func TestCompletedPHYReportDropsReleasedSecondary(t *testing.T) {
	f := live()
	f.netinfo["lteca"] = lteca + "103,7,2,2850,20.0;"
	s, _ := Status(f, 1000)
	if len(s.Carriers) != 3 {
		t.Fatalf("released netinfo carrier survived the current topology: %+v", s.Carriers)
	}
	for _, c := range s.Carriers {
		if c.Band == "B7" {
			t.Fatal("released B7 still counted")
		}
	}
}

func TestCarrierOnlyInThePHYReportIsKept(t *testing.T) {
	f := live()
	f.netinfo["lteca"] = "100,1,24725,200,15.0;"
	s, _ := Status(f, 1000)
	if len(s.Carriers) != 3 {
		t.Fatalf("%+v", s.Carriers)
	}
}

func TestHeaderOnlyPHYReportIsNotASample(t *testing.T) {
	f := live()
	f.at["AT+EDMFAPP=6,4"] = "+EDMFAPP: 6,4,255,0,0\r\nOK\r\n"
	s, _ := Status(f, 1000)
	if s.PHYSampled || carrier(t, s, "LTE SCC 1").Scheduling.State != contract.SchedulingUnknown {
		t.Fatalf("%+v", s)
	}
}

func TestNetinfoFailureIsAnError(t *testing.T) {
	s, err := Status(&fake{callErr: errors.New("gone")}, 1000)
	if err == nil || s.Connection != "unavailable" || s.Carriers == nil || s.Serving == nil {
		t.Fatalf("%+v, %v", s, err)
	}
}

// Stale NR signal keys exist on an LTE connection and must not become a carrier.
func TestLTEIgnoresStaleNRSignal(t *testing.T) {
	s, _ := Status(live(), 1000)
	if len(s.Serving) != 1 || s.Serving[0].RAT != "LTE" {
		t.Fatalf("%+v", s.Serving)
	}
}

// Carried over from the driver's refresh tests.
func TestStandaloneIgnoresStaleLTE(t *testing.T) {
	for _, stale := range []string{"", "111,20,2,6400,20"} {
		s := fromNetinfo(map[string]any{"network_type": "SA", "wan_active_band": "n28", "lteca": stale,
			"nr5g_action_band": "n28", "nr5g_action_channel": "152690", "nr5g_pci": "585", "nr5g_bandwidth": "10"}, 0)
		if s.Mode != "5G SA" || len(s.Serving) != 1 || s.Serving[0].Band != "N28" || len(s.Carriers) != 1 || s.Carriers[0].Role != "NR PCC" {
			t.Fatalf("%+v", s)
		}
	}
}

func TestNRBandDoesNotInventLTE(t *testing.T) {
	s := fromNetinfo(map[string]any{"wan_active_band": "n28", "nr5g_action_band": "n28", "nr5g_action_channel": "152690"}, 0)
	if s.Mode != "5G SA" || s.Serving[0].RAT != "NR" {
		t.Fatalf("%+v", s)
	}
	s = fromNetinfo(map[string]any{"network_type": "LTE", "wan_active_band": "LTE BAND 20"}, 0)
	if s.Mode != "LTE" || s.Serving[0].Band != "B20" {
		t.Fatalf("%+v", s)
	}
}

func TestNRSecondaryCarrierLayouts(t *testing.T) {
	s := fromNetinfo(map[string]any{"network_type": "ENDC", "nr5g_action_band": "N78", "nr5g_action_channel": "641376", "nr5g_bandwidth": "100MHz",
		"nr5g_pci": "284", "nr5g_rsrp": "-111", "nr_multi_ca_scell_info": "0,301,2,n78,642000,80.0,0,-105,-10,18.0;"}, 0)
	if s.Mode != "5G NSA" || len(s.Carriers) != 2 || *s.Carriers[1].Channel != 642000 || *s.Carriers[1].RSRP != -105 || *s.Carriers[0].BandwidthMHz != 100 {
		t.Fatalf("%+v", s)
	}
	s = fromNetinfo(map[string]any{"nr5g_action_band": "n78", "nr5g_action_channel": 641376.0, "nr5g_pci": 284.0,
		"nrca": "0,584,2,78,628032,100,1,-118.0,-13.0,3.0,-106.0;"}, 0)
	if len(s.Carriers) != 2 || s.Carriers[1].Band != "N78" || *s.Carriers[1].Channel != 628032 {
		t.Fatalf("%+v", s)
	}
}

func TestOperatorIsTheNetworkInUse(t *testing.T) {
	f := live()
	f.netinfo["rmcc"], f.netinfo["rmnc"], f.netinfo["network_provider_fullname"] = 234.0, 20.0, "3"
	s, _ := Status(f, 1000)
	if s.Operator == nil || s.Operator.PLMN != "23420" || s.Operator.Name != "3" {
		t.Fatalf("%+v", s.Operator)
	}
	f.netinfo["rmnc"] = 2.0
	if s, _ = Status(f, 1000); s.Operator.PLMN != "23402" {
		t.Fatalf("one-digit MNC: %+v", s.Operator)
	}
	delete(f.netinfo, "rmcc")
	if s, _ = Status(f, 1000); s.Operator != nil {
		t.Fatalf("%+v", s.Operator)
	}
}

func TestNoService(t *testing.T) {
	s := fromNetinfo(map[string]any{"network_type": "", "lte_rsrp": 0.0}, 0)
	if s.Mode != "No service" || s.Connection != "no_service" || len(s.Serving) != 0 {
		t.Fatalf("%+v", s)
	}
	if s = fromNetinfo(map[string]any{"rmcc": 234.0, "rmnc": 20.0}, 0); s.Operator != nil {
		t.Fatalf("no network without service: %+v", s.Operator)
	}
}

func TestReadingsRejectSentinels(t *testing.T) {
	for _, v := range []string{"", "0", "-32768", "x", "-500"} {
		if signal(v, -156, -30) != nil {
			t.Fatalf("%q accepted", v)
		}
	}
	if v := signal("-85.0", -156, -30); v == nil || *v != -85 {
		t.Fatal("real reading lost")
	}
}

func TestENBIsTheCellIDLessItsSector(t *testing.T) {
	for _, c := range []struct {
		n    map[string]any
		want int
	}{
		{map[string]any{"cell_id": float64(256*1234 + 16), "network_type": "LTE"}, 1234},
		{map[string]any{"cell_id": "2570", "network_type": "ENDC"}, 10},
		{map[string]any{"cell_id": float64(0), "network_type": "LTE"}, 0},
		{map[string]any{"network_type": "LTE"}, 0},
		{map[string]any{"cell_id": "x", "network_type": "LTE"}, 0},
		{map[string]any{"cell_id": float64(1 << 28), "network_type": "LTE"}, 0},
		{map[string]any{"cell_id": float64(2570), "network_type": "SA"}, 0},
	} {
		got := enb(c.n)
		if (got == nil) != (c.want == 0) || (got != nil && *got != c.want) {
			t.Fatalf("%v: %v", c.n, got)
		}
	}
}
