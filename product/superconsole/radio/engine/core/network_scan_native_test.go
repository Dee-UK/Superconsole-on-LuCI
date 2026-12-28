package core

import (
	"os"
	"testing"
)

func TestMC7510NativePartialRetainsAllOperators(t *testing.T) {
	b, e := os.ReadFile("testdata/mc7510-p35-direct-lte-partial.bin")
	if e != nil {
		t.Fatal(e)
	}
	cells, status, e := DecodeNativeNetworkScan(b)
	if e != nil {
		t.Fatal(e)
	}
	counts := CountScanCells(cells)
	if status != 1 || len(cells) != 35 || counts.LTE != 22 || counts.NR != 0 {
		t.Fatalf("lost partial cells/operators: status=%d rows=%d counts=%+v", status, len(cells), counts)
	}
	for n := 0; n < len(b); n++ {
		if _, _, e := DecodeNativeNetworkScan(b[:n]); e == nil {
			t.Fatalf("accepted truncation at %d", n)
		}
	}
}

func TestScanMinuteDurations(t *testing.T) {
	for _, seconds := range []int{0, 60, 120, 180, 240, 300, 600} {
		r := NetworkScanRequest{Seconds: seconds}
		if e := r.Validate(); e != nil {
			t.Fatalf("%d: %v", seconds, e)
		}
	}
	for _, seconds := range []int{-1, 1, 59, 61, 301, 360, 601} {
		r := NetworkScanRequest{Seconds: seconds}
		if e := r.Validate(); e == nil {
			t.Fatalf("accepted %d", seconds)
		}
	}
}
