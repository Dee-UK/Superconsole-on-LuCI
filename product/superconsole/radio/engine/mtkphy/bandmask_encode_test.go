package mtkphy

import (
	"reflect"
	"testing"
)

// Observed on an ER701 T830 (8 Dec 2026): AT+EPBSEH? and AT+EPBSEH=? replies.
func TestEncodePackedBandMaskObservedT830(t *testing.T) {
	for _, tc := range []struct {
		raw   string
		bands []int
	}{
		{"080000000000000000002000", []int{28, 78}},
		{"0A0800D5000001A000003C40", []int{1, 3, 5, 7, 8, 20, 26, 28, 38, 40, 41, 71, 75, 76, 77, 78}},
		{"880800C5000027A0", []int{1, 3, 7, 8, 20, 28, 32, 38, 40, 41, 42, 43, 46}},
	} {
		got, err := DecodePackedBandMask(tc.raw)
		if err != nil || !reflect.DeepEqual(got, tc.bands) {
			t.Fatalf("decode %s = %v, %v; want %v", tc.raw, got, err, tc.bands)
		}
		enc, err := EncodePackedBandMask(tc.bands, len(tc.raw)/8)
		if err != nil || enc != tc.raw {
			t.Fatalf("encode %v = %s, %v; want %s", tc.bands, enc, err, tc.raw)
		}
	}
	h, err := ParseEPBSEH(`+EPBSEH: "00000080","00000091","880800C5000027A0","080000000000000000002000"`)
	if err != nil || !reflect.DeepEqual(h.NRSABands, []int{28, 78}) || h.HasSeparateNSA {
		t.Fatalf("ParseEPBSEH = %+v, %v", h, err)
	}
	if _, err := EncodePackedBandMask([]int{97}, 3); err == nil {
		t.Error("a band beyond the mask width must be refused")
	}
	if _, err := EncodePackedBandMask([]int{0}, 3); err == nil {
		t.Error("band 0 must be refused")
	}
}
