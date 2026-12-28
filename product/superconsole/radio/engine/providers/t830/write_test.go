package t830

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"time"

	"modemctl/contract"
	"modemctl/control"
)

// fakeT830 answers the adapter operations with the formats observed on nsmith1979's ER701
// (product-lock-probe, 8 Dec 2026).
type fakeT830 struct {
	lock, rat, bands string
	hybrid           string // EPBSEH reply; empty means the modem does not answer it
	nropt            string // E5GOPT value; empty means the modem does not answer it
	calls            []string
	refuse           bool
}

const (
	observedBands   = "128,145,2282225861,10144,0,0,0,0,0,0"
	observedSupport = "128,145,2315780309,10144,64,0,0,0,0,0"
	// product-nr-probe, 8 Dec 2026
	observedHybrid        = `"00000080","00000091","880800C5000027A0","080000000000000000002000"`
	observedHybridSupport = `"00000080","00000091","8A0800D5000027A000000040","0A0800D5000001A000003C40"`
)

func (f *fakeT830) run(_ context.Context, op, arg string) (string, error) {
	argv, err := controlArgs(op, arg)
	if err != nil {
		return "", err
	}
	f.calls = append(f.calls, strings.Join(argv, " "))
	if f.refuse && strings.HasPrefix(op, "set-") {
		return "", errors.New("exit status 1")
	}
	a := argv[1:]
	switch op {
	case "state":
		out := "lock=" + f.lock + "\nrat=" + f.rat + "\nbands=" + f.bands
		if f.hybrid != "" {
			out += "\nhybrid=" + f.hybrid
		}
		if f.nropt != "" {
			out += "\nnropt=" + f.nropt
		}
		return out, nil
	case "set-mode-sa":
		g, _ := strconv.Atoi(f.nropt)
		if a[1] == "1" {
			g |= 2
		} else {
			g &^= 2
		}
		f.nropt = strconv.Itoa(g)
		f.rat = "13,0," + a[0] + ",0,0"
		return f.rat + ";" + f.nropt, nil
	case "hybrid-supported":
		return observedHybridSupport, nil
	case "set-nr-bands":
		i := strings.LastIndex(f.hybrid, ",")
		f.hybrid = f.hybrid[:i] + `,"` + a[0] + `"`
		return f.hybrid, nil
	case "bands-supported":
		return observedSupport, nil
	case "set-cell-lock":
		if a[0] == "0" {
			f.lock = "0"
		} else {
			f.lock = "1," + a[0] + ",0," + a[1] + "," + a[2]
		}
		return f.lock, nil
	case "set-mode":
		f.rat = "13,0," + a[0] + ",0,0"
		return f.rat, nil
	case "set-bands":
		f.bands = strings.Join(a, ",")
		return f.bands, nil
	}
	return "", errors.New("unhandled")
}

func enable(t *testing.T, kinds ...string) {
	t.Helper()
	dir := t.TempDir()
	EnabledFile = filepath.Join(dir, "enabled")
	if err := os.WriteFile(EnabledFile, []byte(strings.Join(kinds, "\n")+"\n"), 0o644); err != nil {
		t.Fatal(err)
	}
}

func TestReadObservedState(t *testing.T) {
	f := &fakeT830{lock: "0", rat: "13,0,19,0,0", bands: observedBands, nropt: "5"}
	state, err := Device{Run: f.run}.Read()
	if err != nil {
		t.Fatal(err)
	}
	if state[keyLock] != "0" || state[keyMode] != "19" || state[keyLTE] != "1,3,7,8,20,28,32,38,40,41,42,43,46" {
		t.Fatalf("state %v", state)
	}
	f.lock = "garbage"
	state, _ = Device{Run: f.run}.Read()
	if _, ok := state[keyLock]; ok {
		t.Fatal("unparsed lock kept")
	}
}

func TestCellLockPlanAndWrite(t *testing.T) {
	f := &fakeT830{lock: "0", rat: "13,0,19,0,0", bands: observedBands, nropt: "5"}
	d := Device{Run: f.run}
	state, _ := d.Read()
	enable(t)
	if _, err := d.Plan("cells", map[string]any{"slot": "lte", "channel": "1617", "pci": "123"}, state); !errors.Is(err, notEnabled) {
		t.Fatalf("not gated: %v", err)
	}
	enable(t, ChangeCells)
	op, err := d.Plan("cells", map[string]any{"slot": "lte", "channel": "1617", "pci": float64(123)}, state)
	if err != nil || len(op.Changes) != 1 || op.Changes[0] != (contract.Change{Key: keyLock, From: "0", To: "7,1617,123"}) || !op.Disrupts {
		t.Fatalf("plan %+v %v", op, err)
	}
	if err := d.Write(keyLock, "7,1617,123"); err != nil {
		t.Fatal(err)
	}
	if f.calls[len(f.calls)-1] != "set-cell-lock 7 1617 123" {
		t.Fatalf("calls %v", f.calls)
	}
	state, _ = d.Read()
	locks := d.Locks(state)
	if locks.Slots[0].State != contract.LockReported || locks.Slots[0].Requested.Channel != 1617 || locks.Slots[1].State != contract.LockNone {
		t.Fatalf("locks %+v", locks)
	}
	if op, err := d.Plan("cells", map[string]any{"slot": "nr_sa", "clear": true}, state); err != nil || len(op.Changes) != 0 {
		t.Fatalf("NR clear touched the LTE lock: %+v %v", op, err)
	}
	op, err = d.Plan("cells", map[string]any{"slot": "lte", "clear": true}, state)
	if err != nil || op.Changes[0].To != "0" {
		t.Fatalf("clear %+v %v", op, err)
	}
	if err := d.Write(keyLock, "0"); err != nil || f.lock != "0" {
		t.Fatalf("unlock %v %q", err, f.lock)
	}
	for _, bad := range []map[string]any{
		{"slot": "lte", "channel": "1617", "pci": "504"},
		{"slot": "nr_sa", "channel": "9999999", "pci": "1"},
		{"slot": "lte", "channel": "1617;AT", "pci": "1"},
		{"slot": "gsm", "channel": "1", "pci": "1"},
	} {
		if _, err := d.Plan("cells", bad, state); err == nil {
			t.Errorf("accepted %v", bad)
		}
	}
}

func TestModeAndBands(t *testing.T) {
	f := &fakeT830{lock: "0", rat: "13,0,19,0,0", bands: observedBands, nropt: "5"}
	d := Device{Run: f.run}
	state, _ := d.Read()
	enable(t, ChangeMode, ChangeBands)
	op, err := d.Plan("config", map[string]any{"mode": "lte", "lte": []any{float64(1), float64(3), float64(20)}}, state)
	if err != nil || len(op.Changes) != 2 || op.Changes[0].Key != keyLTE || op.Changes[1] != (contract.Change{Key: keyMode, From: "19", To: "3"}) {
		t.Fatalf("plan %+v %v", op, err)
	}
	if _, err := d.Plan("config", map[string]any{"mode": "gsm"}, state); err == nil {
		t.Fatal("unknown mode accepted")
	}
	if _, err := d.Plan("config", map[string]any{"lte": []any{float64(2)}}, state); err == nil {
		t.Fatal("unsupported band accepted")
	}
	if _, err := d.Plan("config", map[string]any{"lte": []any{}}, state); err == nil {
		t.Fatal("empty band list accepted")
	}
	if err := d.Write(keyLTE, "1,3,20"); err != nil {
		t.Fatal(err)
	}
	// GSM and WCDMA masks are carried over from the modem's report.
	if f.bands != "128,145,524293,0,0,0,0,0,0,0" {
		t.Fatalf("bands %q", f.bands)
	}
	if err := d.Write(keyMode, "3"); err != nil || modeID("3") != "lte" {
		t.Fatalf("mode %v", err)
	}
	cfg := d.Config(control.State{keyMode: "3", keyLTE: "1,3,20"}, true)
	if cfg.Mode.Current != "lte" || !cfg.Mode.Writable || len(cfg.Bands.Groups) != 1 || len(cfg.Bands.Groups[0].Supported) != 16 {
		t.Fatalf("config %+v", cfg)
	}
	f.refuse = true
	if d.Write(keyMode, "19") == nil {
		t.Fatal("refused write reported as done")
	}
}

func TestControlArgsClosedSet(t *testing.T) {
	for _, c := range [][2]string{
		{"set-mode", "7"}, {"set-mode", "19;reboot"}, {"set-cell-lock", "9 1 1"}, {"set-cell-lock", "7 1"},
		{"set-bands", "1 2 3"}, {"set-bands", "1 2 3 4 5 6 7 8 9 x"}, {"state", "x"}, {"at", "AT+CFUN=0"},
	} {
		if _, err := controlArgs(c[0], c[1]); err == nil {
			t.Errorf("accepted %v", c)
		}
	}
}

func TestChangeCommandsWithoutAdapter(t *testing.T) {
	r, handled := runChange(nil, []string{"get_config"})
	if !handled || r.OK || r.Error.Code != "unsupported" {
		t.Fatalf("%+v", r)
	}
	r, _ = runChange(nil, []string{"get_job"})
	if !r.OK {
		t.Fatalf("%+v", r)
	}
	if _, handled := runChange(nil, []string{"status"}); handled {
		t.Fatal("status claimed by changes")
	}
}

// Observed on hardware (8 Dec): the modem stored a lock and kept using the old cell, and
// the job reported verified. A lock is proven only by the cell in use.
func TestCellLockProvenByServingCell(t *testing.T) {
	cells := []servingCell{{Role: "pcc", RAT: "LTE", Channel: 223, PCI: 226}, {Role: "scc", RAT: "LTE", Channel: 2850, PCI: 137},
		{Role: "pscell", RAT: "NR", Channel: 632448, PCI: 400}}
	d := Device{Serving: func() ([]servingCell, error) { return cells, nil }, Hold: time.Nanosecond}
	for _, tc := range []struct {
		to   string
		want bool
	}{
		{"7,223,226", true},     // the primary cell
		{"7,2850,137", false},   // only a secondary carrier: not in force
		{"7,224,226", false},    // another channel
		{"11,632448,400", true}, // NR secondary (NSA)
		{"11,223,226", false},   // an LTE cell is not an NR lock
		{"0", true},             // clearing needs only its readback
		{"7,x,1", false},
	} {
		got, err := d.Proves(contract.Change{Key: keyLock, To: tc.to})
		if err != nil || got != tc.want {
			t.Errorf("Proves(%s) = %v, %v; want %v", tc.to, got, err, tc.want)
		}
	}
	if got, _ := d.Proves(contract.Change{Key: keyMode, To: "3"}); !got {
		t.Error("mode needs only its readback")
	}
	// Observed 8 Dec: on the locked cell at first, moved by the network 2 s later.
	reads := 0
	moved := Device{Hold: time.Nanosecond, Serving: func() ([]servingCell, error) {
		reads++
		if reads == 1 {
			return []servingCell{{Role: "pcc", RAT: "LTE", Channel: 1363, PCI: 14}}, nil
		}
		return []servingCell{{Role: "pcc", RAT: "LTE", Channel: 76, PCI: 45}}, nil
	}}
	if got, _ := moved.Proves(contract.Change{Key: keyLock, To: "7,1363,14"}); got || reads != 2 {
		t.Errorf("a lock left after the first read proved: %v (reads %d)", got, reads)
	}
	fail := Device{Serving: func() ([]servingCell, error) { return nil, errors.New("down") }}
	if got, err := fail.Proves(contract.Change{Key: keyLock, To: "7,223,226"}); got || err == nil {
		t.Error("an unreadable serving cell must not prove a lock")
	}
	if got, _ := (Device{}).Proves(contract.Change{Key: keyLock, To: "7,1,1"}); !got {
		t.Error("without a serving reader the readback stands")
	}
}

func TestServingCellsFromStatus(t *testing.T) {
	ch, pci := 2850, 137
	pcc := map[string]any{"role": "pcc", "rat": "LTE", "channel": map[string]any{"dl": map[string]any{"value": ch}}, "identity": map[string]any{"pci": pci}}
	carriers := []any{pcc,
		map[string]any{"role": "scc", "rat": "LTE", "channel": map[string]any{"dl": map[string]any{"value": nil}}, "identity": map[string]any{"pci": 1}},
	}
	got, err := servingCells(reply(map[string]any{"serving": []any{pcc}, "carriers": carriers}))
	if err != nil || len(got) != 1 || got[0] != (servingCell{Role: "pcc", RAT: "LTE", Channel: 2850, PCI: 137}) {
		t.Fatalf("servingCells = %+v, %v", got, err)
	}
	// Observed 8 Dec: a carrier read naming the locked cell while the modem is not
	// registered (no serving cells) proves nothing.
	if got, err := servingCells(reply(map[string]any{"serving": []any{}, "carriers": carriers})); err != nil || len(got) != 0 {
		t.Fatalf("unregistered carriers = %+v, %v; want none", got, err)
	}
	other := map[string]any{"role": "pcc", "rat": "LTE", "channel": map[string]any{"dl": map[string]any{"value": 76}}, "identity": map[string]any{"pci": 45}}
	if got, _ := servingCells(reply(map[string]any{"serving": []any{other}, "carriers": carriers})); len(got) != 0 {
		t.Fatalf("carrier outside the serving cells = %+v; want none", got)
	}
	if _, err := servingCells(failure("temporarily_unavailable", "x", true)); err == nil {
		t.Error("a failed status must not yield cells")
	}
}

// NR bands use the observed EPBSEH format: one packed NR mask for SA and NSA; the other
// masks are kept as the modem reports them.
func TestNRBands(t *testing.T) {
	f := &fakeT830{lock: "0", rat: "13,0,19,0,0", bands: observedBands, nropt: "5", hybrid: observedHybrid}
	d := Device{Run: f.run}
	state, err := d.Read()
	if err != nil || state[keyNR] != "28,78" {
		t.Fatalf("read %v %v", state, err)
	}
	enable(t, ChangeBands)
	op, err := d.Plan("config", map[string]any{"nr": []any{float64(78)}}, state)
	if err != nil || len(op.Changes) != 1 || op.Changes[0] != (contract.Change{Key: keyNR, From: "28,78", To: "78"}) {
		t.Fatalf("plan %+v %v", op, err)
	}
	if !strings.Contains(op.Summary[0], "5G NR bands: n28, n78 → n78") {
		t.Fatalf("summary %q", op.Summary)
	}
	if _, err := d.Plan("config", map[string]any{"nr": []any{float64(79)}}, state); err == nil {
		t.Fatal("unsupported NR band accepted")
	}
	if _, err := d.Plan("config", map[string]any{"nr": []any{}}, state); err == nil {
		t.Fatal("empty NR band list accepted")
	}
	if err := d.Write(keyNR, "78"); err != nil {
		t.Fatal(err)
	}
	if f.hybrid != `"00000080","00000091","880800C5000027A0","000000000000000000002000"` {
		t.Fatalf("hybrid %q", f.hybrid)
	}
	if got := f.calls[len(f.calls)-1]; got != "set-nr-bands 000000000000000000002000" {
		t.Fatalf("call %q", got)
	}
	cfg := d.Config(control.State{keyLTE: "1,3", keyNR: "78"}, true)
	if len(cfg.Bands.Groups) != 2 || cfg.Bands.Groups[1].ID != "nr" || len(cfg.Bands.Groups[1].Supported) != 16 || !cfg.Bands.Groups[1].Writable {
		t.Fatalf("config %+v", cfg.Bands)
	}
	// A modem that does not report EPBSEH offers no NR group and refuses NR plans.
	g := &fakeT830{lock: "0", rat: "13,0,19,0,0", bands: observedBands, nropt: "5"}
	plain := Device{Run: g.run}
	st, _ := plain.Read()
	if _, err := plain.Plan("config", map[string]any{"nr": []any{float64(78)}}, st); err == nil {
		t.Fatal("NR plan accepted without an NR readback")
	}
	for _, bad := range []string{"0000", "00000000X", "0000000g", "000000000000000000000000000000000000000000"} {
		if _, err := controlArgs("set-nr-bands", bad); err == nil {
			t.Errorf("mask %q accepted", bad)
		}
	}
}

// The five modes (owner choice, 8 Dec 2026): 4G/5G NSA and SA-and-NSA differ only in the
// 5G SA setting (E5GOPT bit 2, observed 5 = SA off); SA only turns SA on; 4G only and
// 3G/4G/5G leave it as it is.
func TestModesWithSASetting(t *testing.T) {
	f := &fakeT830{lock: "0", rat: "13,0,19,0,0", bands: observedBands, nropt: "5"}
	d := Device{Run: f.run}
	state, _ := d.Read()
	if state[keyMode] != "19" || modeID(state[keyMode]) != "lte_nr_nsa" {
		t.Fatalf("observed 4G/5G with SA off read as %q", state[keyMode])
	}
	enable(t, ChangeMode)
	op, err := d.Plan("config", map[string]any{"mode": "nr_sa"}, state)
	if err != nil || len(op.Changes) != 1 || op.Changes[0] != (contract.Change{Key: keyMode, From: "19", To: "15"}) {
		t.Fatalf("plan %+v %v", op, err)
	}
	if !strings.Contains(op.Summary[0], "4G / 5G NSA → 5G SA only") {
		t.Fatalf("summary %q", op.Summary)
	}
	for _, tc := range []struct{ value, call, nropt string }{
		{"15", "set-mode-sa 15 1", "7"},
		{"19+sa", "set-mode-sa 19 1", "7"},
		{"19", "set-mode-sa 19 0", "5"},
		{"3", "set-mode 3", "5"},
	} {
		if err := d.Write(keyMode, tc.value); err != nil {
			t.Fatalf("write %s: %v", tc.value, err)
		}
		if got := f.calls[len(f.calls)-1]; got != tc.call || f.nropt != tc.nropt {
			t.Fatalf("write %s: call %q nropt %s", tc.value, got, f.nropt)
		}
	}
	f.rat, f.nropt = "13,0,19,0,0", "7"
	if st, _ := d.Read(); st[keyMode] != "19+sa" || modeID(st[keyMode]) != "lte_nr" {
		t.Fatalf("4G/5G with SA on read as %q", st[keyMode])
	}
	// Without the 5G options, 4G/5G is ambiguous and left unknown; other modes are not.
	f.nropt = ""
	if st, _ := d.Read(); st[keyMode] != "" {
		t.Fatalf("ambiguous mode read as %q", st[keyMode])
	}
	f.rat = "13,0,3,0,0"
	if st, _ := d.Read(); st[keyMode] != "3" {
		t.Fatalf("4G only read as %q", st[keyMode])
	}
	cfg := d.Config(control.State{keyMode: "19+sa"}, true)
	if cfg.Mode.Current != "lte_nr" || len(cfg.Mode.Supported) != 5 {
		t.Fatalf("config %+v", cfg.Mode)
	}
	for _, bad := range []string{"14 1", "19 2", "15", "3 1"} {
		if _, err := controlArgs("set-mode-sa", bad); err == nil {
			t.Errorf("set-mode-sa %q accepted", bad)
		}
	}
}
