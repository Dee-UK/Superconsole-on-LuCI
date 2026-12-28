//go:build operatortool

package mc7510

import (
	"encoding/hex"
	"encoding/json"
	"fmt"
	"math"
	"modemctl/core"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
)

func TestDirectSurveyKeepsLTEWhenNRFails(t *testing.T) {
	d := &driver{}
	calls := 0
	partial := uint32(1)
	d.runDirectSurveyWith(core.NetworkScanRequest{RAT: 0, Seconds: 120}, "native", make(chan struct{}), t.TempDir(), func(mask uint32, seconds int, dir string) directScanPhase {
		calls++
		if calls == 1 {
			if mask != 4 {
				t.Fatal(mask)
			}
			return directScanPhase{Settled: true, Cells: []core.NetworkScanCell{{RAT: "LTE", PCI: 1, ARFCN: 6175, PLMN: "23420", CellID: "123"}}, NetworkScanPhase: core.NetworkScanPhase{Status: &partial, Outcome: "partial"}}
		}
		if calls == 2 {
			if mask != 128 {
				t.Fatal(mask)
			}
			return directScanPhase{NetworkScanPhase: core.NetworkScanPhase{Error: "NR confirmation missing"}}
		}
		t.Fatal("retried after failure")
		return directScanPhase{}
	}, func() string { return "verified" })
	if calls != 2 || len(d.scanState.Cells) != 1 || d.scanState.Error == "" || d.scanState.Outcome != "partial" {
		t.Fatalf("lost LTE/failure: %+v", d.scanState)
	}
}
func TestDirectAccumulatorStopsOnUncertainTermination(t *testing.T) {
	d := &driver{}
	calls := 0
	d.runDirectSurveyWith(core.NetworkScanRequest{Seconds: 120}, "accumulate", make(chan struct{}), t.TempDir(), func(uint32, int, string) directScanPhase { calls++; return directScanPhase{} }, func() string { return "verified" })
	if calls != 1 || d.scanState.Error == "" || d.scanState.Outcome != "failed" {
		t.Fatalf("unsafe retry: %+v", d.scanState)
	}
}
func TestMergeDirectSurveyPreservesOperatorsAndSamples(t *testing.T) {
	c := core.NetworkScanCell{RAT: "LTE", CellID: "123", PLMN: "23420", RSRP: -90, RSRQ: -10}
	old := []core.NetworkScanCell{c}
	c.RSRP = -100
	c.RSRQ = -12
	old = mergeDirectCells(old, []core.NetworkScanCell{c})
	c.PLMN = "23415"
	old = mergeDirectCells(old, []core.NetworkScanCell{c})
	if len(old) != 2 || old[0].RSRP != -90 || old[0].RSRQ != -10 {
		t.Fatal(old)
	}
	c.PLMN = "23420"
	c.RSRP = math.NaN()
	old = mergeDirectCells(old, []core.NetworkScanCell{c})
	if old[0].RSRP != -90 {
		t.Fatal(old)
	}
}
func TestDirectPhaseClosesInputAndRequiresCancel(t *testing.T) {
	if runtime.GOOS == "windows" {
		t.Skip("shell transport simulator")
	}
	raw, err := os.ReadFile("../../core/testdata/mc7510-p35-direct-lte-partial.bin")
	if err != nil {
		t.Fatal(err)
	}
	for _, ack := range []bool{true, false} {
		t.Run(fmt.Sprint(ack), func(t *testing.T) {
			bin := t.TempDir()
			cancel := ""
			if ack {
				cancel = "echo 'CANCEL 841954240000000010004c04414208000000040000000000'\n"
			}
			script := "#!/bin/sh\nfor arg do remote=\"$arg\"; done\ncase \"$remote\" in\n *'cat >'*) cat >/dev/null;exit 0;;\n 'rm -f '*) exit 0;;\nesac\necho STARTED\necho 'FINISH timeout'\n" + cancel + "echo 'SCAN " + hex.EncodeToString(raw) + "'\necho 'SETTLED 1'\ncat >/dev/null\n"
			if err := os.WriteFile(filepath.Join(bin, "ssh"), []byte(script), 0700); err != nil {
				t.Fatal(err)
			}
			t.Setenv("PATH", bin+string(os.PathListSeparator)+os.Getenv("PATH"))
			p := (&driver{}).runDirectScanPhase(Config{SSHHost: "root@test.invalid"}, 4, 1, make(chan struct{}), t.TempDir())
			if p.Settled != ack || len(p.Cells) != 35 || (p.Error != "") == ack {
				t.Fatalf("bad partial validation: %+v", p)
			}
		})
	}
}

// Explicit opt-in only. Never runs against hardware during ordinary go test.
func TestDirectSurveyLiveOptIn(t *testing.T) {
	path := os.Getenv("MODEMCTL_LIVE_SCAN_CONFIG")
	if path == "" {
		t.Skip("live scan not requested")
	}
	b, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	var cfg Config
	if err = json.Unmarshal(b, &cfg); err != nil {
		t.Fatal(err)
	}
	root := os.Getenv("MODEMCTL_LIVE_SCAN_EVIDENCE")
	if root == "" {
		root = t.TempDir()
	}
	d := &driver{}
	seconds := 10
	if os.Getenv("MODEMCTL_LIVE_LONG") == "1" {
		seconds = 60
	}
	for _, mask := range []uint32{4, 128} {
		p := d.runDirectScanPhase(cfg, mask, seconds, make(chan struct{}), filepath.Join(root, fmt.Sprint(mask)))
		t.Logf("RAT=%s seconds=%d rows=%d outcome=%s settled=%t", p.RAT, p.Elapsed, len(p.Cells), p.Outcome, p.Settled)
		if p.Error != "" || !p.Settled {
			t.Fatal(p.Error)
		}
	}
	out, err := sshExec(cfg, scanBaselineCommand(), nil, 40e9, true)
	if err != nil {
		t.Fatal(err)
	}
	if strings.TrimSpace(string(out)) == "" {
		t.Fatal("missing recovery evidence")
	}
}

func TestDirectAccumulatorAlternatesAndStopsWithResults(t *testing.T) {
	d := &driver{}
	stop := make(chan struct{})
	calls := 0
	status := uint32(0)
	d.runDirectSurveyWith(core.NetworkScanRequest{RAT: 0, Seconds: 120}, "accumulate", stop, t.TempDir(), func(mask uint32, seconds int, dir string) directScanPhase {
		calls++
		want := uint32(4)
		if calls == 2 {
			want = 128
			close(stop)
		}
		if mask != want || seconds != 10 {
			t.Fatalf("mask=%d seconds=%d", mask, seconds)
		}
		rat := "LTE"
		if mask == 128 {
			rat = "NR"
		}
		return directScanPhase{Settled: true, Cells: []core.NetworkScanCell{{RAT: rat, PLMN: "23420", CellID: "123"}}, NetworkScanPhase: core.NetworkScanPhase{RAT: rat, Status: &status, Outcome: "completed"}}
	}, func() string { return "verified" })
	if calls != 2 || len(d.scanState.Cells) != 2 || d.scanState.FinishReason != "stopped" || d.scanState.Error != "" {
		t.Fatalf("bad accumulated stop: %+v", d.scanState)
	}
}

func TestDirectScanSSHIsIndependent(t *testing.T) {
	args := strings.Join(sshArgs(Config{SSHHost: "root@test.invalid", scanDedicated: true}, "probe", 8), " ")
	if !strings.Contains(args, "ControlMaster=no") || !strings.Contains(args, "ControlPath=none") || strings.Contains(args, "ControlMaster=auto") {
		t.Fatal(args)
	}
}
func TestDirectPhaseRecoversSavedResponseAfterSSHLoss(t *testing.T) {
	if runtime.GOOS == "windows" {
		t.Skip("shell transport simulator")
	}
	raw, err := os.ReadFile("../../core/testdata/mc7510-p35-direct-lte-partial.bin")
	if err != nil {
		t.Fatal(err)
	}
	bin := t.TempDir()
	script := `#!/bin/sh
for arg do remote="$arg"; done
case "$remote" in
 *'cat >'*) cat >/dev/null; exit 0;;
 'rm -f '*) exit 0;;
 'cat '*)
 echo 'FINISH stopped'
 echo 'CANCEL 841954240000000010004c04414208000000040000000000'
 echo 'SCAN ` + hex.EncodeToString(raw) + `'
 echo 'SETTLED 1'
 exit 0;;
esac
echo STARTED
exit 255
`
	if err := os.WriteFile(filepath.Join(bin, "ssh"), []byte(script), 0700); err != nil {
		t.Fatal(err)
	}
	t.Setenv("PATH", bin+string(os.PathListSeparator)+os.Getenv("PATH"))
	d := &driver{}
	p := d.runDirectScanPhase(Config{SSHHost: "root@test.invalid"}, 4, 1, make(chan struct{}), t.TempDir())
	if !p.Settled || p.Error != "" || len(p.Cells) != 35 || len(d.scanState.Warnings) != 1 || p.FinishReason != "connection_lost" {
		t.Fatalf("lost recovered partial result: %+v %+v", p, d.scanState)
	}
}

func TestDirectSurveyRetriesOnlyProvenUnstartedRadio(t *testing.T) {
	d := &driver{}
	calls := 0
	status := uint32(0)
	d.runDirectSurveyWith(core.NetworkScanRequest{RAT: 0, Seconds: 120}, "native", make(chan struct{}), t.TempDir(), func(mask uint32, seconds int, dir string) directScanPhase {
		calls++
		want := uint32(4)
		if calls == 3 {
			want = 128
		}
		if mask != want {
			t.Fatalf("wrong retry radio %d", mask)
		}
		if calls == 1 {
			return directScanPhase{NotStarted: true, NetworkScanPhase: core.NetworkScanPhase{Error: "launch failed"}}
		}
		return directScanPhase{Settled: true, NetworkScanPhase: core.NetworkScanPhase{Status: &status, Outcome: "completed"}}
	}, func() string { return "verified" })
	if calls != 3 || d.scanState.Error != "" || d.scanState.Outcome != "completed" {
		t.Fatalf("bad retry: %+v", d.scanState)
	}
}
