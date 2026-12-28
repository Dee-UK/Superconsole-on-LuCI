package y5

import (
	"strings"
	"testing"
)

func TestBuildCellLockArgs(t *testing.T) {
	t.Run("clear", func(t *testing.T) {
		args, summary, err := buildCellLockArgs(cellListLockReq{Clear: true})
		if err != nil || len(args) != 1 || args[0] != "clear" {
			t.Fatalf("clear: args=%v err=%v", args, err)
		}
		if !strings.Contains(summary, "Clear") {
			t.Fatalf("clear summary=%q", summary)
		}
	})

	t.Run("lte and nr with wildcard pci", func(t *testing.T) {
		args, _, err := buildCellLockArgs(cellListLockReq{Cells: []cellLockEntry{
			{RAT: "lte", Channel: "1617", PCI: "177"},
			{RAT: "lte", Channel: "200", PCI: "any"},
			{RAT: "nr", Channel: "646272", PCI: "441", Band: "N78"},
		}})
		if err != nil {
			t.Fatalf("unexpected err: %v", err)
		}
		want := []string{"set", "L,1617,177", "L,200,65535", "N,646272,441,78"}
		if strings.Join(args, " ") != strings.Join(want, " ") {
			t.Fatalf("args=%v want=%v", args, want)
		}
	})

	t.Run("rejects empty set", func(t *testing.T) {
		if _, _, err := buildCellLockArgs(cellListLockReq{}); err == nil {
			t.Fatal("expected error for empty set")
		}
	})

	t.Run("rejects out-of-range pci", func(t *testing.T) {
		if _, _, err := buildCellLockArgs(cellListLockReq{Cells: []cellLockEntry{
			{RAT: "lte", Channel: "1617", PCI: "999"},
		}}); err == nil {
			t.Fatal("expected error for LTE PCI > 503")
		}
	})

	t.Run("nr needs valid band only when given", func(t *testing.T) {
		if _, _, err := buildCellLockArgs(cellListLockReq{Cells: []cellLockEntry{
			{RAT: "nr", Channel: "646272", PCI: "any", Band: "9999"},
		}}); err == nil {
			t.Fatal("expected error for NR band > 1024")
		}
	})
}

func TestCellLockStateRoundTrip(t *testing.T) {
	t.Setenv("HOME", t.TempDir()) // redirect dataDir() under a temp home
	cfg := Config{Router: "https://192.168.9.9"}

	if st, err := loadCellLockState(cfg); err != nil || st != nil {
		t.Fatalf("expected no state, got st=%v err=%v", st, err)
	}

	set := cellLockState{Applied: "2026-10-15T12:00:00Z", Summary: "Lock LTE", Cells: []cellLockEntry{{RAT: "lte", Channel: "1617", PCI: "177"}}}
	if err := saveCellLockState(cfg, set); err != nil {
		t.Fatalf("save set: %v", err)
	}
	got, err := loadCellLockState(cfg)
	if err != nil || got == nil || got.Cleared || len(got.Cells) != 1 || got.Cells[0].Channel != "1617" {
		t.Fatalf("load set: got=%+v err=%v", got, err)
	}

	// Clear (unlock) must flip the remembered state to cleared.
	if err := saveCellLockState(cfg, cellLockState{Applied: "2026-10-15T13:00:00Z", Cleared: true, Summary: "Clear all native cell locks"}); err != nil {
		t.Fatalf("save clear: %v", err)
	}
	got, err = loadCellLockState(cfg)
	if err != nil || got == nil || !got.Cleared || len(got.Cells) != 0 {
		t.Fatalf("load clear: got=%+v err=%v", got, err)
	}
}
