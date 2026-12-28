package t830

import "testing"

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
	// The GTCCINFO decoders follow the row's network type.
	want("GTCCINFO NR RSRP", encodedRSRP("59", "NR"), -97)
	want("GTCCINFO NR RSRQ", encodedRSRQ("64", "NR"), -11)
	want("GTCCINFO LTE RSRP", encodedRSRP("59", "LTE"), -81)
	want("GTCCINFO LTE RSRQ", encodedRSRQ("24", "LTE"), -7.5)
	if encodedRSRP("120", "LTE") != nil || encodedRSRQ("40", "LTE") != nil {
		t.Error("an out-of-range LTE code decoded")
	}
	if encodedRSRP("120", "NR") == nil || encodedRSRQ("100", "NR") == nil {
		t.Error("a valid NR code was refused")
	}
}
