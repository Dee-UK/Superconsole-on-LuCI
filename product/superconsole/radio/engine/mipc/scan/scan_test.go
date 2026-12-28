package scan

import (
	"encoding/binary"
	"encoding/hex"
	"errors"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"

	"modemctl/contract"
	"modemctl/control"
)

func tlv(tag uint16, value []byte) []byte {
	b := make([]byte, (len(value)+4+7)&^7)
	binary.LittleEndian.PutUint16(b, tag)
	binary.LittleEndian.PutUint16(b[2:], uint16(len(value)))
	copy(b[4:], value)
	return b
}

func descriptor(tag, base, count uint16) []byte {
	b := make([]byte, 16)
	binary.LittleEndian.PutUint16(b, tag)
	binary.LittleEndian.PutUint16(b[12:], base)
	binary.LittleEndian.PutUint16(b[14:], count)
	return b
}

func frame(body ...[]byte) []byte {
	head := []byte{0x84, 0x19, 0x54, 0x24, 0, 0, 0, 0, 0x10, 0, 0x4c, 4, 0x40, 0x42, 0, 0}
	for _, b := range body {
		head = append(head, b...)
	}
	binary.LittleEndian.PutUint16(head[14:], uint16(len(head)-16))
	return head
}

func lteFrame(rsrp int32) []byte {
	cell := make([]byte, 29)
	binary.LittleEndian.PutUint32(cell[1:], 1300)
	binary.LittleEndian.PutUint32(cell[5:], 100)
	binary.LittleEndian.PutUint32(cell[9:], uint32(rsrp))
	rsrq := int32(-48)
	binary.LittleEndian.PutUint32(cell[13:], uint32(rsrq))
	binary.LittleEndian.PutUint32(cell[17:], 32767)
	binary.LittleEndian.PutUint64(cell[21:], 1234*256+5)
	radio := make([]byte, 6)
	binary.LittleEndian.PutUint16(radio, 3)
	op := make([]byte, 39)
	copy(op, "23420")
	return frame(tlv(0, []byte{0, 0, 0, 0}), tlv(0x103, []byte{1}), tlv(0x8104, cell), descriptor(0x8105, 0x200, 1), tlv(0x8109, radio), tlv(0x200, op))
}

func TestDecodeReadsACell(t *testing.T) {
	cells, status, err := Decode(lteFrame(-400))
	if err != nil || status != 0 || len(cells) != 1 {
		t.Fatalf("%v %d %d", err, status, len(cells))
	}
	c := cells[0]
	if c.RAT != "LTE" || c.Band != 3 || c.ARFCN != 1300 || c.PCI != 100 || c.PLMN != "23420" || c.Operator != "Three" || *c.RSRP != -100 || *c.RSRQ != -12 || c.SNR != nil || *c.MastID != 1234 || *c.SectorID != 5 {
		t.Fatalf("%+v", c)
	}
}

func TestDecodeReadsTheCapturedFrame(t *testing.T) {
	raw, err := os.ReadFile("../../core/testdata/mc7510-p35-direct-lte-partial.bin")
	if err != nil {
		t.Skip("capture not present")
	}
	if cells, status, err := Decode(raw); err != nil || status != 1 || len(cells) == 0 {
		t.Fatalf("%v %d %d", err, status, len(cells))
	}
}

func TestDecodeRefusesDamage(t *testing.T) {
	good := lteFrame(-400)
	for name, raw := range map[string][]byte{"short": good[:10], "magic": append([]byte{0}, good[1:]...), "cut": good[:len(good)-8]} {
		if _, _, err := Decode(raw); err == nil {
			t.Fatal(name)
		}
	}
	bad := lteFrame(-400)
	copy(bad[len(bad)-40:], "2342X")
	if _, _, err := Decode(bad); err == nil {
		t.Fatal("a non-numeric PLMN was accepted")
	}
}

func TestMergeKeepsTheStrongestReading(t *testing.T) {
	weak, strong := -110.0, -90.0
	a, b := Cell{RAT: "LTE", PCI: 1, RSRP: &weak}, Cell{RAT: "LTE", PCI: 1, RSRP: &strong}
	if got := merge([]Cell{a}, []Cell{b}); len(got) != 1 || *got[0].RSRP != -90 {
		t.Fatalf("%+v", got)
	}
	if got := merge([]Cell{b}, []Cell{a}); *got[0].RSRP != -90 {
		t.Fatalf("%+v", got)
	}
}

func TestPlanBoundsARequest(t *testing.T) {
	for _, data := range []map[string]any{{"seconds": 5.0}, {"seconds": 601.0}, {"seconds": 60.5}, {}, {"seconds": 60.0, "rat": 3.0}} {
		var r control.Refusal
		if _, err := Plan(data); !errors.As(err, &r) {
			t.Fatalf("%v: %v", data, err)
		}
	}
	if d, err := Plan(map[string]any{"seconds": 60.0}); err != nil || d.Seconds() != 180 {
		t.Fatal(d, err)
	}
}

func runner(t *testing.T, script string) Runner {
	t.Helper()
	dir, _ := os.MkdirTemp("", "sc")
	t.Cleanup(func() { os.RemoveAll(dir) })
	path := filepath.Join(dir, "helper")
	os.WriteFile(path, []byte("#!/bin/sh\n"+script+"\n"), 0o700)
	return Runner{Helper: path, Dir: filepath.Join(dir, "scan")}
}

func work(r Runner, data map[string]any) contract.Outcome {
	return r.Work(control.Task{Data: data, Progress: func(string) {}})
}

func TestStandardScanRunsEachRATOnce(t *testing.T) {
	r := runner(t, `echo "$1" >> "$0.masks"; echo SCAN `+hex.EncodeToString(lteFrame(-400))+`; echo 'SETTLED 0'`)
	out := work(r, map[string]any{"seconds": 60.0})
	if out.Result != contract.ResultVerified {
		t.Fatalf("%+v", out)
	}
	masks, _ := os.ReadFile(r.Helper + ".masks")
	if strings.Fields(string(masks))[0] != "4" || strings.Fields(string(masks))[1] != "128" {
		t.Fatalf("%q", masks)
	}
	s := r.Read()
	if s.Running || s.Outcome != "completed" || len(s.Cells) != 1 {
		t.Fatalf("%+v", s)
	}
}

func TestAPartialResultIsNotCalledComplete(t *testing.T) {
	r := runner(t, `echo SCAN `+hex.EncodeToString(append([]byte{}, statusFrame(1)...))+`; echo 'SETTLED 1'`)
	out := work(r, map[string]any{"seconds": 60.0, "rat": 2.0})
	if out.Result != contract.ResultAcknowledged || r.Read().Outcome != "partial" {
		t.Fatalf("%+v %+v", out, r.Read())
	}
}

func statusFrame(status byte) []byte { return frame(tlv(0, []byte{status, 0, 0, 0})) }

func TestAFailedPhaseStartsNoOther(t *testing.T) {
	r := runner(t, `echo run >> "$0.runs"; exit 8`)
	if out := work(r, map[string]any{"seconds": 60.0}); out.Result != contract.ResultFailed {
		t.Fatalf("%+v", out)
	}
	if runs, _ := os.ReadFile(r.Helper + ".runs"); strings.Count(string(runs), "run") != 1 {
		t.Fatalf("%q", runs)
	}
}

func TestSettledMustMatchTheModemStatus(t *testing.T) {
	r := runner(t, `echo SCAN `+hex.EncodeToString(lteFrame(-400))+`; echo 'SETTLED 1'`)
	if out := work(r, map[string]any{"seconds": 60.0, "rat": 2.0}); out.Result == contract.ResultVerified {
		t.Fatalf("%+v", out)
	}
}

func TestCheckAdmitsOtherDaemonBuildsButRefusesABusyChannel(t *testing.T) {
	dir := t.TempDir()
	proc := filepath.Join(dir, "proc")
	pid := func(n int, comm, exe, fd string) {
		base := filepath.Join(proc, strconv.Itoa(n))
		os.MkdirAll(filepath.Join(base, "fd"), 0o700)
		os.WriteFile(filepath.Join(base, "comm"), []byte(comm+"\n"), 0o600)
		os.WriteFile(filepath.Join(base, "exe"), []byte(exe), 0o600)
		if fd != "" {
			os.Symlink(fd, filepath.Join(base, "fd", "3"))
		}
	}
	os.MkdirAll(proc, 0o700)
	r := runner(t, `echo SCAN `+hex.EncodeToString(lteFrame(-400))+`; echo 'SETTLED 0'`)
	r.Proc = proc
	if err := r.Check(); err == nil || !strings.Contains(err.Error(), "not running") {
		t.Fatal(err)
	}
	pid(10, "zte_topsw_nwinf", "changed firmware", "")
	if err := r.Check(); err != nil {
		t.Fatal(err)
	}
	// The binary need not even be readable: it is not used as a version gate.
	os.Remove(filepath.Join(proc, "10", "exe"))
	if err := r.Check(); err != nil {
		t.Fatal(err)
	}
	if out := work(r, map[string]any{"seconds": 20.0, "rat": 2.0}); out.Result != contract.ResultVerified || len(r.Read().Cells) != 1 {
		t.Fatalf("%+v %+v", out, r.Read())
	}
	pid(11, "other", "", channel)
	if err := r.Check(); err == nil || !strings.Contains(err.Error(), "using") {
		t.Fatal(err)
	}
	os.Remove(filepath.Join(proc, "11", "fd", "3"))
	os.Remove(r.Helper)
	if err := r.Check(); err == nil || !strings.Contains(err.Error(), "helper is missing") {
		t.Fatal(err)
	}
}

func TestAnAccumulatorThatUsesItsBudgetHasFinished(t *testing.T) {
	r := runner(t, `sleep 1; echo SCAN `+hex.EncodeToString(lteFrame(-400))+`; echo 'SETTLED 0'`)
	out := work(r, map[string]any{"seconds": 2.0, "rat": 2.0, "backend": "accumulate"})
	if out.Result != contract.ResultVerified || r.Read().Outcome != "completed" {
		t.Fatalf("%+v %+v", out, r.Read())
	}
}

func TestAnNRIdentitySplitsIntoMastAndCell(t *testing.T) {
	c := Cell{RAT: "NR", PLMN: "23415"}
	c.identify(0x17EB01B7)
	if *c.GNBID != 24492 || *c.NRCellID != 439 {
		t.Fatalf("%d %d", *c.GNBID, *c.NRCellID)
	}
	other := Cell{RAT: "NR", PLMN: "99999"}
	other.identify(0x17EB01B7)
	if other.GNBID != nil || other.NRCellID != nil {
		t.Fatal("an unknown network's split was guessed")
	}
}
