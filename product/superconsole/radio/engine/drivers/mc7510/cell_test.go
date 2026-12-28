//go:build operatortool

package mc7510

import (
	"modemctl/core"
	"testing"
)

func TestCellLockValidation(t *testing.T) {
	for _, req := range []core.CellLockReq{
		{Slot: "nr-nsa", PCI: "1", Channel: "640000"},
		{Slot: "lte", PCI: "504", Channel: "100"},
		{Slot: "lte", PCI: "-1", Channel: "100"},
		{Slot: "nr-sa", PCI: "1", Channel: "640000", SCS: "99"},
		{Slot: "nr-sa", PCI: "1", Channel: "3279166", SCS: "30"},
		{Slot: "lte", PCI: "0", Channel: "0"},
	} {
		if _, _, err := cellLockSpec(req); err == nil {
			t.Errorf("accepted %+v", req)
		}
	}
	for _, req := range []core.CellLockReq{
		{Slot: "lte", PCI: "503", Channel: "100"},
		{Slot: "nr-nsa", PCI: "1007", Channel: "640000", Band: "N78"},
		{Slot: "nr-sa", PCI: "1007", Channel: "640000", SCS: "30"},
	} {
		if _, _, err := cellLockSpec(req); err != nil {
			t.Errorf("%+v: %v", req, err)
		}
	}
}
func TestNVRAMLayout(t *testing.T) {
	raw := make([]byte, 8308)
	copy(raw, []byte("LID\x00003\x00"))
	copy(raw[8:], []byte{10, 238, 0, 0, 2, 0, 0, 0, 194, 15, 0, 0})
	copy(raw[160:], "1A-3A-010")
	got, err := decodeRunningWhitelist(raw)
	if err != nil || len(got) != 1 || got[0] != "1A-3A-010" {
		t.Fatalf("%v %v", got, err)
	}
	for _, n := range []int{0, 160, 2176, 8307} {
		if _, err := decodeRunningWhitelist(raw[:n]); err == nil {
			t.Errorf("accepted length %d", n)
		}
	}
	raw[4234] = 'X'
	if _, err := decodeRunningWhitelist(raw); err == nil {
		t.Fatal("accepted ambiguous records")
	}
}

func TestCellTupleStates(t *testing.T) {
	for _, tc := range []struct {
		raw                  string
		nr, readable, locked bool
	}{
		{"0,0", false, true, false}, {"0,0,0", true, true, false},
		{"0,1300", false, true, true}, {"501,1300", false, true, true}, {"123,640000,78", true, true, true},
		{"", false, false, false}, {"bad", false, false, false}, {"0", false, false, false},
		{"1,", false, false, false}, {"999,1300", false, false, false}, {"1,640000,0", true, false, false},
	} {
		slot := core.CellSlot{}
		readCellTuple(&slot, tc.raw, tc.nr)
		if slot.Readable != tc.readable || slot.Locked != tc.locked {
			t.Errorf("%q: %+v", tc.raw, slot)
		}
	}
}
