package t830

import (
	"context"
	"encoding/binary"
	"encoding/hex"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"

	"modemctl/mipc/celllist"
	"time"

	"modemctl/contract"
	"modemctl/control"
)

// confirmFor answers a 0x44d request with a 0x44e confirmation of the same transaction.
func confirmFor(reqHex string, status uint32) string {
	req, _ := hex.DecodeString(reqHex)
	b := []byte{0x84, 0x19, 0x54, 0x24, 0, 0, 0, 0, 0x10, 0, 0x4e, 0x04, req[12], req[13], 8, 0}
	tlv := make([]byte, 8)
	binary.LittleEndian.PutUint16(tlv[2:], 4)
	binary.LittleEndian.PutUint32(tlv[4:], status)
	return hex.EncodeToString(append(b, tlv...))
}

type fakeLists struct {
	mu      sync.Mutex
	ops     []string
	status  uint32
	serving []servingCell
	up      bool
}

func (f *fakeLists) device(t *testing.T) Device {
	return Device{Hold: time.Millisecond, Run: func(_ context.Context, op, arg string) (string, error) {
		if _, err := controlArgs(op, arg); err != nil {
			t.Fatalf("adapter would refuse %s: %v", op, err)
		}
		f.mu.Lock()
		defer f.mu.Unlock()
		f.ops = append(f.ops, op)
		switch op {
		case "cell-list":
			return "SUBMITTING\nCONFIRM " + confirmFor(arg, f.status) + "\nEXIT 0", nil
		case "reselect":
			return "OK", nil
		}
		return "", nil
	}, Serving: func() ([]servingCell, error) { return f.serving, nil }}
}

func TestCellListVerifiedAndCleared(t *testing.T) {
	f := &fakeLists{up: true, serving: []servingCell{{Role: "pcc", RAT: "LTE", Channel: 1363, PCI: 14}, {Role: "pscell", RAT: "NR", Channel: 641376, PCI: 502}}}
	l := cellLists{dev: f.device(t), dir: t.TempDir(), connected: func() (bool, error) { return f.up, nil }, settle: 50 * time.Millisecond}
	// Cells picked from a scan carry their band, LTE included.
	data := map[string]any{"cells": []any{map[string]any{"rat": "lte", "channel": "1363", "pci": "14", "band": 3.0}, map[string]any{"rat": "nr", "channel": "641376", "pci": "any", "band": 78.0}}}
	out := l.Work(control.Task{Data: data, Progress: func(string) {}})
	if out.Result != contract.ResultVerified || strings.Join(f.ops, ",") != "cell-list,reselect" {
		t.Fatalf("%+v %v", out, f.ops)
	}
	if last := l.last(); last == nil || last.Outcome != "accepted" || len(last.Cells) != 2 {
		t.Fatalf("last %+v", last)
	}
	// Only the NR PSCell on the list still counts; an LTE secondary cell does not.
	f.serving = []servingCell{{Role: "scc", RAT: "LTE", Channel: 1363, PCI: 14}}
	if out := l.Work(control.Task{Data: data, Progress: func(string) {}}); out.Result != contract.ResultAcknowledged {
		t.Fatalf("scc matched: %+v", out)
	}
	f.ops = nil
	if out := l.Work(control.Task{Data: map[string]any{"clear": true}, Progress: func(string) {}}); out.Result != contract.ResultAcknowledged || strings.Join(f.ops, ",") != "cell-list,reselect" || !l.last().Cleared {
		t.Fatalf("clear %+v %v", out, f.ops)
	}
}

func TestCellListRejectedAndLostConnection(t *testing.T) {
	f := &fakeLists{status: 5}
	l := cellLists{dev: f.device(t), dir: t.TempDir(), connected: func() (bool, error) { return f.up, nil }, settle: 50 * time.Millisecond}
	data := map[string]any{"cells": []any{map[string]any{"rat": "lte", "channel": "76", "pci": "45"}}}
	if out := l.Work(control.Task{Data: data, Progress: func(string) {}}); out.Result != contract.ResultFailed || !strings.Contains(out.Detail, "status 5") || len(f.ops) != 1 {
		t.Fatalf("rejected %+v %v", out, f.ops)
	}
	// Accepted, but no service returns: retain the requested list.
	f.status, f.ops = 0, nil
	out := l.Work(control.Task{Data: data, Progress: func(string) {}})
	if out.Result != contract.ResultAcknowledged || out.Recovery != "unverified" || strings.Join(f.ops, ",") != "cell-list,reselect" || l.last().Cleared || l.last().Outcome != "accepted" {
		t.Fatalf("lost %+v %v", out, f.ops)
	}
	// An adapter that never ran the helper is "not sent".
	l.dev.Run = func(context.Context, string, string) (string, error) {
		return "NOT_SENT helper not installed\nEXIT 0", nil
	}
	if out := l.Work(control.Task{Data: data, Progress: func(string) {}}); out.Result != contract.ResultFailed || !strings.Contains(out.Detail, "Nothing was sent") {
		t.Fatalf("not sent %+v", out)
	}
}

func TestCellListPlan(t *testing.T) {
	path := filepath.Join(t.TempDir(), "enabled")
	os.WriteFile(path, []byte(ChangeCells+"\n"), 0o600)
	old := EnabledFile
	EnabledFile = path
	defer func() { EnabledFile = old }()
	d := Device{}
	cells := map[string]any{"cells": []any{map[string]any{"rat": "lte", "channel": "1363", "pci": "14"}}}
	if op, err := d.cellListPlan(cells, control.State{keyLock: "0"}); err != nil || op.Kind != cellListKind || !op.Disrupts {
		t.Fatalf("plan %+v %v", op, err)
	}
	if _, err := d.cellListPlan(cells, control.State{keyLock: "7,1363,14"}); err == nil {
		t.Fatal("list accepted over a single-cell lock")
	}
	if _, err := d.cellListPlan(map[string]any{"clear": true}, control.State{keyLock: "7,1363,14"}); err != nil {
		t.Fatalf("clear refused: %v", err)
	}
	if _, err := d.cellListPlan(map[string]any{"cells": []any{map[string]any{"rat": "nr", "channel": "641376", "pci": "502"}}}, control.State{keyLock: "0"}); err == nil {
		t.Fatal("NR cell without a band accepted")
	}
	if f := capabilities(nil, true, false).(map[string]any)["features"].(map[string]feature)["cellLock"]; f.MaxSlots != listMax {
		t.Fatalf("cellLock %+v", f)
	}
	for _, bad := range []string{"cell-list 84195424", "cell-list " + strings.Repeat("ab", 40), "reselect x"} {
		op, arg, _ := strings.Cut(bad, " ")
		if _, err := controlArgs(op, arg); err == nil {
			t.Fatalf("%q accepted", bad)
		}
	}
}

func TestOnListShowsEveryCellInUse(t *testing.T) {
	list := []celllist.Cell{{RAT: "lte", Channel: "1300", PCI: "any"}, {RAT: "nr", Channel: "641376", PCI: "any"}}
	cells := []servingCell{{Role: "pcc", RAT: "LTE", Channel: 1300, PCI: 7}, {Role: "scc", RAT: "LTE", Channel: 6300, PCI: 9}, {Role: "pscell", RAT: "NR", Channel: 641376, PCI: 2}}
	shown, ok := onList(cells, list)
	if !ok || shown != "pcc LTE 1300 PCI 7 (on the list), scc LTE 6300 PCI 9, pscell NR 641376 PCI 2 (on the list)" {
		t.Fatalf("%v %q", ok, shown)
	}
	if _, ok := onList(cells[1:2], list); ok {
		t.Fatal("a secondary carrier does not engage a list")
	}
	if d := engagedDetail("x", 1); strings.Contains(d, "alternatives") {
		t.Fatal(d)
	}
	if d := engagedDetail("x", 4); !strings.Contains(d, "other 3 listed cells") {
		t.Fatal(d)
	}
}
