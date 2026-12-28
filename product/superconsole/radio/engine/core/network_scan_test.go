package core

import (
	"encoding/csv"
	"encoding/json"
	"math"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestNRIdentityWidthsAndPLMN(t *testing.T) {
	for _, tc := range []struct {
		cid  uint64
		bits uint8
		gnb  uint32
		cell uint16
	}{
		{0x241A4000C, 22, 591504, 12},
		{(1 << 36) - 1, 22, (1 << 22) - 1, 16383},
		{(1 << 36) - 1, 32, (1 << 32) - 1, 15},
	} {
		g, c, ok := SplitNRCellIdentity(tc.cid, tc.bits)
		if !ok || g != tc.gnb || c != tc.cell {
			t.Fatalf("NCI %X / %d: got %d/%d (%v), want %d/%d", tc.cid, tc.bits, g, c, ok, tc.gnb, tc.cell)
		}
		if uint64(g)<<(36-tc.bits)|uint64(c) != tc.cid {
			t.Fatal("identity does not reconstruct NCI")
		}
	}
	for _, tc := range []struct {
		cid  uint64
		bits uint8
	}{{1 << 36, 22}, {1, 21}, {1, 33}} {
		if _, _, ok := SplitNRCellIdentity(tc.cid, tc.bits); ok {
			t.Fatal("accepted invalid NCI/width", tc)
		}
	}
	c := NetworkScanCell{RAT: "NR", PLMN: "23430"}
	c.SetIdentity(0x241A4000C)
	if c.GNBID == nil || *c.GNBID != 591504 || c.NRCellID == nil || *c.NRCellID != 12 || c.GNBBits != 22 || c.NRIdentityBasis == "" || c.CellID != "241A4000C" {
		t.Fatalf("%+v", c)
	}
	c.PLMN = "99999"
	c.SetIdentity(0x241A4000C)
	if c.GNBID != nil || c.NRCellID != nil || c.GNBBits != 0 || c.NRIdentityBasis != "" {
		t.Fatal("unknown PLMN inherits an assumed split")
	}
	c.PLMN = "23430"
	c.SetIdentity(1 << 36)
	if c.GNBID != nil {
		t.Fatal("out-of-range NCI split")
	}
}

func TestScanEmergencyAndDerivedIdentityEvidence(t *testing.T) {
	c := NetworkScanCell{RAT: "NR", PLMN: "23430"}
	c.SetIdentity(0x241A4000C)
	esn := NetworkScanCell{RAT: "LTE", PLMN: "23432", Operator: "Virgin Mobile"}
	esn.SetIdentity(0x267FD2)
	if !esn.Emergency || esn.Operator != "EE ESN" || IsEmergencyPLMN("23430") {
		t.Fatalf("%+v", esn)
	}
	dir := t.TempDir()
	if err := SaveNetworkScan(dir, NetworkScanState{Cells: []NetworkScanCell{c, esn}}); err != nil {
		t.Fatal(err)
	}
	b, err := os.ReadFile(filepath.Join(dir, "results.json"))
	if err != nil || !strings.Contains(string(b), `"emergency": true`) || !strings.Contains(string(b), `"gnb_bits": 22`) {
		t.Fatalf("%s %v", b, err)
	}
	b, err = os.ReadFile(filepath.Join(dir, "cells.csv"))
	if err != nil {
		t.Fatal(err)
	}
	rows, err := csv.NewReader(strings.NewReader(string(b))).ReadAll()
	if err != nil || len(rows) != 3 {
		t.Fatalf("%v %v", rows, err)
	}
	fields := map[string]string{}
	for i, k := range rows[0] {
		fields[k] = rows[1][i]
	}
	if fields["NR gNB ID"] != "591504" || fields["NR local cell ID"] != "12" || fields["Cell ID"] != "241A4000C" || fields["NR identity basis"] == "" || rows[2][5] != "23432" {
		t.Fatalf("%v", rows)
	}
}

func TestScanOutcomePreservesPartialAndMissing(t *testing.T) {
	for _, tc := range []struct {
		reason string
		status uint32
		got    bool
		count  int
		want   string
	}{{"", 0, true, 0, "completed"}, {"", 0, false, 0, "failed"}, {"timeout", 0, true, 4, "partial"}, {"stopped", 0, true, 4, "partial"}, {"", 1, true, 4, "partial"}, {"", 2, true, 4, "failed"}, {"timeout", 0, false, 0, "timed_out"}} {
		if got := ScanOutcome(tc.reason, tc.status, tc.got, tc.count); got != tc.want {
			t.Fatalf("%+v: %s", tc, got)
		}
	}
}
func TestScanCountsPLMNAndMissingSignal(t *testing.T) {
	c := NetworkScanCell{RAT: "LTE", Band: 3, ARFCN: 1363, PCI: 405, RSRP: ScanSignal(math.MaxInt32)}
	c.SetIdentity(0x267f10)
	cells := []NetworkScanCell{c, c}
	cells[1].PLMN = "23415"
	if n := CountScanCells(cells); n.LTE != 1 || n.NR != 0 {
		t.Fatal(n)
	}
	b, e := json.Marshal(c)
	if e != nil || !strings.Contains(string(b), `"rsrp":null`) {
		t.Fatalf("%s %v", b, e)
	}
	dir := t.TempDir()
	if e = SaveNetworkScan(dir, NetworkScanState{Cells: cells, Outcome: "partial"}); e != nil {
		t.Fatal(e)
	}
	if b, e = os.ReadFile(filepath.Join(dir, "cells.csv")); e != nil || !strings.Contains(string(b), "partial") {
		t.Fatal(e)
	}
}
