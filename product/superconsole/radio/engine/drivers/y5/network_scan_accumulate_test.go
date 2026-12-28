package y5

import (
	"errors"
	"modemctl/core"
	"strings"
	"testing"
)

func TestAccumulationStopsAfterUncertainTermination(t *testing.T) {
	for _, withCells := range []bool{false, true} {
		d := &driver{}
		calls := 0
		d.runNetworkScanAccumulateWith(0, 120, make(chan struct{}), t.TempDir(), func(networkScanState) {}, func(r, secs int, dir string) y5ScanPhase {
			calls++
			if calls > 1 {
				t.Fatal("submitted another scan after unconfirmed termination")
			}
			cells := []networkScanCell{}
			if withCells {
				cells = append(cells, networkScanCell{RAT: "LTE", Band: 3, ARFCN: 1363, PCI: 405, CellID: "267F10", PLMN: "23420"})
			}
			return y5ScanPhase{Started: true, Cells: cells, Warnings: []string{"Scan termination was not confirmed"}, NetworkScanPhase: core.NetworkScanPhase{Error: "cancel acknowledgement missing"}}
		}, func() string { return "verified" })
		want := "failed"
		if withCells {
			want = "partial"
		}
		if calls != 1 || d.scanState.Error == "" || len(d.scanState.Warnings) != 1 || d.scanState.Outcome != want || len(d.scanState.Cells) != map[bool]int{true: 1, false: 0}[withCells] {
			t.Fatalf("lost error or retained cells: %+v", d.scanState)
		}
	}
}

func TestAccumulationPreservesPLMNsAndStrongestSample(t *testing.T) {
	d := &driver{}
	stop := make(chan struct{})
	calls := 0
	status := uint32(0)
	cell := networkScanCell{RAT: "LTE", Band: 3, ARFCN: 1363, PCI: 405, CellID: "267F10", PLMN: "23420", RSRP: -90}
	d.runNetworkScanAccumulateWith(0, 120, stop, t.TempDir(), func(networkScanState) {}, func(r, secs int, dir string) y5ScanPhase {
		calls++
		cells := []networkScanCell{cell}
		if calls == 2 {
			cells[0].RSRP = -100
			other := cell
			other.PLMN = "23415"
			cells = append(cells, other)
			close(stop)
		}
		return y5ScanPhase{Started: true, Settled: true, Cells: cells, NetworkScanPhase: core.NetworkScanPhase{Status: &status}}
	}, func() string { return "verified" })
	if calls != 2 || len(d.scanState.Cells) != 2 || d.scanState.Cells[0].RSRP != -90 || d.scanState.Counts.LTE != 1 {
		t.Fatalf("bad accumulation: %+v", d.scanState)
	}
}

func TestCellLockRefreshRequiresATAcknowledgement(t *testing.T) {
	for _, tc := range []struct {
		reply string
		err   error
		ok    bool
	}{
		{"AT+CFUN=1\r\nOK\r\n", nil, true},
		{"ERROR\r\n", nil, false}, {"+CME ERROR: 100\r\n", nil, false},
		{"OK\r\nERROR\r\n", nil, false}, {"", nil, false}, {"OK", errors.New("SSH lost"), false},
	} {
		got := cellLockRefreshResult(tc.reply, tc.err)
		if strings.Contains(got, "refresh acknowledged") != tc.ok {
			t.Fatalf("%q: %s", tc.reply, got)
		}
	}
}
