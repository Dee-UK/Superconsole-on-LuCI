package mtkphy

import "testing"

func TestPartialUplinkSlotKeepsScheduledRate(t *testing.T) {
	raw := "+EDMFAPP: 6,4,13,1,0\r\n" +
		"+EDMFAPP: 6,4,\"LTE PCC\",3,486,1363,5,5,1,0,1,0,4,0,0,9,-2,4,1,17,0,9300,255,255,255,255,0,0,15,2\r\nOK\r\n"
	report, err := ParseCarrierReport(raw)
	if err != nil || len(report.Carriers) != 1 {
		t.Fatalf("carrier decode: %+v %v", report, err)
	}
	ul := report.Carriers[0]
	if ul.ULLayers != nil || ul.ULPRB != nil || ul.ULModulation != "-" || ul.ULMbps == nil || *ul.ULMbps <= 0 {
		t.Fatalf("partial uplink slot: %+v", ul)
	}
}

func TestServingSignalAndShortTrailingField(t *testing.T) {
	// P35 dual-n78 batch 7. The serving and TRS fields refer to different quantities.
	const nr = "+EDMFAPP: 6,10,0,1\n+EDMFAPP: 6,10,\"NR PCC\",126,3,-112,51,64,0,8,-109,7,-113,72,-94,-84\n"
	report, err := ParseMeasurementReport(nr)
	if err != nil {
		t.Fatal(err)
	}
	m := report.Carriers[0]
	if m.SSBBestBeamID == nil || *m.SSBBestBeamID != 0 || *m.RSRPDBm != -106 || *m.RSRQDB != -11.5 || *m.TRSSNRAverage != 7 {
		t.Fatal(m)
	}
	// RG500L omits the trailing measurement-bandwidth RSSI.
	r, err := ParseLegacyMeasurementReport("+EDMFAPP: 6,10,1,0\n+EDMFAPP: 6,10,\"LTE PCC\",105,2,49,24,82,-75")
	if err != nil {
		t.Fatal(err)
	}
	m = r.Carriers[0]
	if m.SSBBestBeamID != nil || *m.RSRPDBm != -91 || *m.RSSIDBm != -75 || m.RSSISecondaryDBm != nil {
		t.Fatal(m)
	}
}

func TestLegacyBeamBounds(t *testing.T) {
	for _, code := range []string{"63", "64", "255"} {
		raw := "+EDMFAPP: 6,10,0,1\n+EDMFAPP: 6,10,\"NR PCC\",126,3,-112,51,64," + code + ",8,-109,7,-113,72,-94"
		r, err := ParseLegacyMeasurementReport(raw)
		if err != nil || len(r.Carriers) != 1 {
			t.Fatalf("beam %s: %v", code, err)
		}
		id := r.Carriers[0].SSBBestBeamID
		if (code == "63" && (id == nil || *id != 63)) || (code != "63" && id != nil) {
			t.Fatalf("unexpected beam for %s", code)
		}
	}
}
