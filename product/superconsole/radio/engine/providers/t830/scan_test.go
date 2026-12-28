package t830

import (
	"context"
	"encoding/binary"
	"encoding/hex"
	"errors"
	"os"
	"path/filepath"
	"sync"
	"testing"
	"time"

	"modemctl/contract"
	"modemctl/control"
)

// The 3GPP TS 27.007 shape, with names that are illustrative.
const copsAnswer = `+COPS: (2,"Alpha UK","Alpha","23415",7),(1,"Beta","Beta","23410",7),(3,"Gamma","Gamma","23420",7),(1,"Alpha UK","Alpha","23415",11),(1,"Alpha UK","Alpha","23415",7),,(0,1,2,3,4),(0,1,2)
OK`

func TestParseOperators(t *testing.T) {
	got := parseOperators(copsAnswer)
	want := []Network{{"23415", "Alpha UK", "LTE", "current"}, {"23410", "Beta", "LTE", "available"},
		{"23420", "Gamma", "LTE", "forbidden"}, {"23415", "Alpha UK", "NR", "available"}}
	if len(got) != len(want) {
		t.Fatalf("got %+v", got)
	}
	for i := range want {
		if got[i] != want[i] {
			t.Fatalf("entry %d: got %+v want %+v", i, got[i], want[i])
		}
	}
	if n := filterRAT(got, 1); len(n) != 1 || n[0].RAT != "NR" {
		t.Fatalf("NR filter: %+v", n)
	}
	if n := filterRAT(got, 2); len(n) != 3 {
		t.Fatalf("LTE filter: %+v", n)
	}
	if len(parseOperators("+COPS: ,,(0,1,2,3,4),(0,1,2)\nOK")) != 0 {
		t.Fatal("modes and formats read as networks")
	}
}

// surveyFrame builds a synthetic MIPC survey reply with one LTE cell (no capture):
// status 0, count 1, the 29-byte cell record, its band and one operator entry.
func surveyFrame() string {
	tlv := func(tag uint16, v []byte) []byte {
		b := binary.LittleEndian.AppendUint16(nil, tag)
		b = binary.LittleEndian.AppendUint16(b, uint16(len(v)))
		b = append(b, v...)
		for len(b)%8 != 0 {
			b = append(b, 0)
		}
		return b
	}
	cell := make([]byte, 29)
	binary.LittleEndian.PutUint32(cell[1:], 1300)
	binary.LittleEndian.PutUint32(cell[5:], 7)
	binary.LittleEndian.PutUint32(cell[9:], uint32(0xFFFFFFFF-399)) // -400: -100 dBm
	binary.LittleEndian.PutUint32(cell[13:], uint32(0xFFFFFFFF-39))
	binary.LittleEndian.PutUint32(cell[17:], 40)
	binary.LittleEndian.PutUint64(cell[21:], 0x1234507)
	op := make([]byte, 39)
	copy(op, "23499")
	copy(op[7:], "Test")
	array := make([]byte, 16)
	binary.LittleEndian.PutUint16(array, 0x8105)
	binary.LittleEndian.PutUint16(array[12:], 0x200)
	binary.LittleEndian.PutUint16(array[14:], 1)
	var body []byte
	body = append(body, tlv(0, []byte{0, 0, 0, 0})...)
	body = append(body, tlv(0x103, []byte{1})...)
	body = append(body, tlv(0x8104, cell)...)
	body = append(body, array...)
	body = append(body, tlv(0x8109, []byte{3, 0, 0, 0, 0, 0})...)
	body = append(body, tlv(0x200, op)...)
	head := []byte{0x84, 0x19, 0x54, 0x24, 0, 0, 0, 0, 0x10, 0, 0x4c, 0x04, 0x40, 0x42, 0, 0}
	binary.LittleEndian.PutUint16(head[14:], uint16(len(body)))
	return hex.EncodeToString(append(head, body...))
}

func TestAccumulatorUsesSharedWorker(t *testing.T) {
	var ops []string
	o := operatorScan{dir: t.TempDir()}
	o.run = func(_ context.Context, op, arg string) (string, error) {
		if _, err := controlArgs(op, arg); err != nil {
			t.Fatal(err)
		}
		ops = append(ops, arg)
		if len(ops) == 2 {
			if err := o.cancel(); err != nil {
				t.Fatal(err)
			}
		}
		if len(ops) > 2 {
			t.Fatal("survey continued after stop")
		}
		return "STARTED\nSCAN " + surveyFrame() + "\nSETTLED 0", nil
	}
	o.Work(control.Task{Data: map[string]any{"backend": "accumulate", "rat": 0.0, "seconds": 60.0}, Progress: func(string) {}})
	s := o.read()
	if len(ops) != 2 || ops[0] != "4 10" || ops[1] != "128 10" || len(s.Cells) != 1 || s.Running || s.Backend != "accumulate" {
		t.Fatalf("operations %v, result %+v", ops, s)
	}
}

func TestMinimumAccumulatorBudget(t *testing.T) {
	calls := 0
	o := operatorScan{dir: t.TempDir(), run: func(_ context.Context, op, arg string) (string, error) {
		calls++
		if op != "scan-cells" || arg != "4 10" || calls != 1 {
			t.Fatalf("unexpected operation %s %s", op, arg)
		}
		return "STARTED\nSCAN " + surveyFrame() + "\nSETTLED 0", nil
	}}
	o.Work(control.Task{Data: map[string]any{"backend": "accumulate", "rat": 2.0, "seconds": 10.0}, Progress: func(string) {}})
	if calls != 1 || len(o.read().Cells) != 1 {
		t.Fatal("minimum survey budget lost its first pass")
	}
}

func TestCellSurveyWork(t *testing.T) {
	dir := t.TempDir()
	var ops []string
	o := operatorScan{dir: dir, run: func(_ context.Context, op, arg string) (string, error) {
		if _, err := controlArgs(op, arg); err != nil {
			t.Fatalf("adapter would refuse %s %q: %v", op, arg, err)
		}
		ops = append(ops, op+" "+arg)
		return "STARTED\nSCAN " + surveyFrame() + "\nSETTLED 0", nil
	}}
	out := o.Work(control.Task{Data: map[string]any{"rat": 0.0, "seconds": 45.0}, Progress: func(string) {}})
	if out.Result != contract.ResultVerified || len(ops) != 2 || ops[0] != "scan-cells 4 45" || ops[1] != "scan-cells 128 45" {
		t.Fatalf("outcome %+v ops %v", out, ops)
	}
	s := o.read()
	if s.Running || s.Outcome != "completed" || s.Backend != "native" || len(s.Cells) != 2 || len(s.Networks) != 0 {
		t.Fatalf("state %+v", s)
	}
	c, _ := s.Cells[0].(map[string]any)
	if c["rat"] != "LTE" || c["arfcn"] != 1300.0 || c["pci"] != 7.0 || c["band"] != 3.0 || c["plmn"] != "23499" || c["rsrp"] != -100.0 {
		t.Fatalf("cell %+v", c)
	}

	// LTE only; a reply that does not decode fails the job without cells.
	ops = nil
	o.run = func(_ context.Context, op, arg string) (string, error) {
		ops = append(ops, op+" "+arg)
		return "STARTED\nSCAN 841954\nSETTLED 0", nil
	}
	if out := o.Work(control.Task{Data: map[string]any{"rat": 2.0}, Progress: func(string) {}}); out.Result != contract.ResultFailed || len(ops) != 1 || ops[0] != "scan-cells 4 60" {
		t.Fatalf("bad reply: %+v %v", out, ops)
	}
}

func TestSurveyFallsBackToOperatorSearch(t *testing.T) {
	dir := t.TempDir()
	var ops []string
	o := operatorScan{dir: dir, run: func(_ context.Context, op, arg string) (string, error) {
		ops = append(ops, op)
		if op == "scan-cells" {
			return "", errors.New("exit status 75") // helper not installed
		}
		return copsAnswer, nil
	}}
	out := o.Work(control.Task{Data: map[string]any{"rat": 0.0}, Progress: func(string) {}})
	if out.Result != contract.ResultVerified || len(ops) != 2 || ops[1] != "scan-operators" {
		t.Fatalf("outcome %+v ops %v", out, ops)
	}
	if s := o.read(); s.Backend != "operators" || len(s.Networks) != 4 || len(s.Cells) != 0 {
		t.Fatalf("state %+v", s)
	}
}

func TestCellSurveyStop(t *testing.T) {
	dir := t.TempDir()
	stopRequested := make(chan struct{})
	var mu sync.Mutex // scan-stop runs alongside scan-cells, as on the router
	var ops []string
	o := operatorScan{dir: dir, run: func(ctx context.Context, op, arg string) (string, error) {
		mu.Lock()
		ops = append(ops, op)
		mu.Unlock()
		if op == "scan-stop" {
			close(stopRequested)
			return "", nil
		}
		select {
		case <-stopRequested:
			return "STARTED\nSCAN " + surveyFrame() + "\nCANCEL 00\nSETTLED 0", nil
		case <-ctx.Done():
			return "", ctx.Err()
		}
	}}
	go func() {
		time.Sleep(200 * time.Millisecond)
		o.cancel()
	}()
	out := o.Work(control.Task{Data: map[string]any{"rat": 0.0, "seconds": 10.0}, Progress: func(string) {}})
	s := o.read()
	mu.Lock()
	n := len(ops)
	mu.Unlock()
	if out.Result != contract.ResultAcknowledged || s.Outcome != "stopped" || len(s.Cells) != 1 || n != 2 {
		t.Fatalf("stop: %+v %+v %v", out, s, ops)
	}
	if _, err := os.Stat(filepath.Join(dir, scanCancelName)); err == nil {
		t.Fatal("stop request left behind")
	}
}

func TestScanPlanAndCapability(t *testing.T) {
	op, err := scanPlan(map[string]any{"rat": 2.0, "seconds": 120.0, "backend": "sdk"})
	if err != nil || op.Kind != scanName || !op.Disrupts || op.Guard < scanTimeout {
		t.Fatalf("plan %+v %v", op, err)
	}
	if long, _ := scanPlan(map[string]any{"rat": 0.0, "seconds": 180.0}); long.Guard < 2*180*time.Second {
		t.Fatalf("guard does not cover two surveys: %v", long.Guard)
	}
	for _, bad := range []string{"4 9", "4 181", "8 60", "4", "4 60 1", "128 0x10"} {
		if _, err := controlArgs("scan-cells", bad); err == nil {
			t.Fatalf("scan-cells %q accepted", bad)
		}
	}
	if _, err := controlArgs("scan-stop", "x"); err == nil {
		t.Fatal("scan-stop with an argument accepted")
	}
	if _, err := scanPlan(map[string]any{"rat": 5.0}); err == nil {
		t.Fatal("bad radio accepted")
	}
	if f := capabilities(nil, true, false).(map[string]any)["features"].(map[string]feature)["scan"]; f.State != "supported" {
		t.Fatalf("scan %+v", f)
	}
}
