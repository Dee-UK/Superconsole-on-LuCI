package mipc

import (
	"testing"

	"modemctl/measurement"
)

// Observed on nsmith1979's ER701 (8 Dec 2026): the n78 PSCell's headline read -81 dBm, 12 dB
// and 16.5 dB (LTE offsets) while its RX paths read -99..-103 dBm, -11 dB and 10..14 dB.
// The raw codes behind those headlines are 59, 64 and 73.
func TestNRSignalEncodings(t *testing.T) {
	want := func(name string, got *float64, v float64) {
		t.Helper()
		if got == nil || *got != v {
			t.Errorf("%s = %v, want %v", name, got, v)
		}
	}
	want("NR RSRP", caEncodedRSRP(59, "NR"), -97)
	want("NR RSRQ", caEncodedRSRQ(64, "NR"), -11)
	want("NR SINR", caEncodedSINR(73, "NR"), 13.5)
	// LTE rows keep their encodings.
	want("LTE RSRP", caEncodedRSRP(59, "LTE"), -81)
	want("LTE RSRQ", caEncodedRSRQ(24, "LTE"), -8)
	want("LTE SINR", caEncodedSINR(73, "LTE"), 16.5)
	// Out of range and unavailable codes.
	if caEncodedRSRQ(128, "NR") != nil || caEncodedSINR(-1, "NR") != nil || caEncodedRSRP(255, "NR") != nil {
		t.Error("an invalid NR code decoded")
	}
}

func TestNativeCellIndexBindsSparseSecondary(t *testing.T) {
	const row = "NR_V1\t1\t8\tNR SCC 8\t126\t3\t59\t64\t73\t-94\t-110\t1\t7\t-109\t8\t-113\n"
	r, err := ParseMeasurements(row + "DONE\t0\t1\n")
	if err != nil {
		t.Fatal(err)
	}
	topology := measurement.CarrierReport{Carriers: []measurement.CarrierDetail{{Role: "NR_SCC1", RawRole: "NR SCC 8"}, {Role: "NR_SCC2", RawRole: "NR SCC 3"}}}
	topology.Apply(r)
	signal := topology.Carriers[0].RSRPDBm
	if signal == nil || *signal != -97 || topology.Carriers[1].RSRPDBm != nil {
		t.Fatal(topology.Carriers)
	}
	for _, bad := range []string{row + "DONE\t0\t2\n", row + row + "DONE\t0\t2\n", "DONE\t0\t0\n" + row} {
		if _, err := ParseMeasurements(bad); err == nil {
			t.Fatal("accepted an inconsistent frame")
		}
	}
}
