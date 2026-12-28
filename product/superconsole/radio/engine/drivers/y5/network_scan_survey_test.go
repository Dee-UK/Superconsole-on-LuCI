//go:build operatortool

package y5

import (
	"encoding/hex"
	"modemctl/core"
	"os"
	"path/filepath"
	"runtime"
	"testing"
)

func capturedPhase(t *testing.T, file string) y5ScanPhase {
	t.Helper()
	raw, err := os.ReadFile(filepath.Join("testdata", "scan", file))
	if err != nil {
		t.Fatal(err)
	}
	cells, status, err := decodeNetworkScan(raw)
	if err != nil {
		t.Fatal(err)
	}
	p := y5ScanPhase{Cells: cells, Started: true, Settled: status != 2, NetworkScanPhase: core.NetworkScanPhase{Status: &status}}
	if status == 2 {
		p.Error = "modem reported that the scan failed"
	}
	return p
}
func TestY5CapturedSurveyResults(t *testing.T) {
	for _, tc := range []struct {
		name          string
		status        uint32
		rows, lte, nr int
	}{
		{"lte-partial.bin", 1, 32, 21, 0}, {"nr-partial.bin", 1, 1, 0, 1}, {"failed.bin", 2, 0, 0, 0},
	} {
		t.Run(tc.name, func(t *testing.T) {
			p := capturedPhase(t, tc.name)
			n := core.CountScanCells(p.Cells)
			if *p.Status != tc.status || len(p.Cells) != tc.rows || n.LTE != tc.lte || n.NR != tc.nr {
				t.Fatalf("status %d, rows %d, counts %+v", *p.Status, len(p.Cells), n)
			}
		})
	}
}
func TestY5SequentialSurveyPreservesLTE(t *testing.T) {
	for _, nrFile := range []string{"nr-partial.bin", "failed.bin"} {
		t.Run(nrFile, func(t *testing.T) {
			calls, published := 0, 0
			phases := y5ScanSurvey(0, 300, make(chan struct{}), func(r, seconds int) y5ScanPhase {
				if seconds != 150 {
					t.Fatalf("phase budget %d", seconds)
				}
				calls++
				if calls == 1 {
					if r != 2 {
						t.Fatal("LTE must run first")
					}
					return capturedPhase(t, "lte-partial.bin")
				}
				if r != 1 || published != 1 {
					t.Fatal("LTE must be published before NR")
				}
				return capturedPhase(t, nrFile)
			}, func(p y5ScanPhase) { published++ })
			if calls != 2 || len(phases[0].Cells) != 32 || y5ScanOutcome(phases, false, 2) != "partial" {
				t.Fatal("lost LTE partial survey")
			}
		})
	}
}
func TestY5StopAndUncertainTermination(t *testing.T) {
	for _, mode := range []string{"before", "during LTE", "during NR", "uncertain"} {
		t.Run(mode, func(t *testing.T) {
			stop := make(chan struct{})
			calls := 0
			if mode == "before" {
				close(stop)
			}
			phases := y5ScanSurvey(0, 120, stop, func(r, seconds int) y5ScanPhase {
				calls++
				if seconds != 60 {
					t.Fatal(seconds)
				}
				p := capturedPhase(t, "lte-partial.bin")
				if mode == "during LTE" || (mode == "during NR" && calls == 2) {
					close(stop)
				}
				if mode == "uncertain" {
					p.Settled = false
					p.Error = "SSH connection lost"
				}
				return p
			}, func(y5ScanPhase) {})
			expected := 1
			if mode == "before" {
				expected = 0
			}
			if mode == "during NR" {
				expected = 2
			}
			if calls != expected || len(phases) != expected {
				t.Fatalf("unexpected next phase: %d", calls)
			}
		})
	}
}
func TestY5SingleRATAndNaturalCompletion(t *testing.T) {
	for _, rat := range []int{1, 2} {
		phases := y5ScanSurvey(rat, 600, make(chan struct{}), func(r, seconds int) y5ScanPhase {
			if r != rat || seconds != 600 {
				t.Fatal(r, seconds)
			}
			status := uint32(0)
			return y5ScanPhase{Settled: true, NetworkScanPhase: core.NetworkScanPhase{Status: &status}}
		}, func(y5ScanPhase) {})
		if len(phases) != 1 || y5ScanOutcome(phases, false, 1) != "completed" {
			t.Fatal("natural empty completion lost")
		}
	}
}

// Replace SSH with a local protocol simulator. Never contact a modem.
func TestY5PhaseRetainsCellsAfterStorageOrSSHFailure(t *testing.T) {
	if runtime.GOOS == "windows" {
		t.Skip("POSIX simulator")
	}
	dir := t.TempDir()
	script := `#!/bin/sh
for arg do remote="$arg"; done
case "$remote" in
  *'chmod 700'*) cat >/dev/null; printf '/usr/lib/libqlril.so\n'; exit 0;;
  'rm -f '*) exit 0;;
  /tmp/modemctl-scan-*/scan*)
    printf 'STARTED\nFINISH timeout\nSCAN %s\n' "$SCAN_HEX"
    exit "$SCAN_EXIT";;
  *) exit 99;;
esac
`
	if err := os.WriteFile(filepath.Join(dir, "ssh"), []byte(script), 0700); err != nil {
		t.Fatal(err)
	}
	t.Setenv("PATH", dir+string(os.PathListSeparator)+os.Getenv("PATH"))
	raw, err := os.ReadFile("testdata/scan/lte-partial.bin")
	if err != nil {
		t.Fatal(err)
	}
	t.Setenv("SCAN_HEX", hex.EncodeToString(raw))
	for _, failSSH := range []bool{false, true} {
		t.Run(map[bool]string{false: "disk", true: "ssh"}[failSSH], func(t *testing.T) {
			exit := "0"
			if failSSH {
				exit = "1"
			}
			t.Setenv("SCAN_EXIT", exit)
			evidence := filepath.Join(t.TempDir(), "not-a-directory")
			if err := os.WriteFile(evidence, []byte("occupied"), 0600); err != nil {
				t.Fatal(err)
			}
			d := &driver{}
			p := d.runNetworkScanPhase(Config{}, 2, 60, make(chan struct{}), evidence)
			if len(p.Cells) != 32 || p.Status == nil || *p.Status != 1 || len(p.Warnings) == 0 {
				t.Fatalf("results lost: %+v", p)
			}
			if p.Settled == failSSH {
				t.Fatalf("incorrect next-phase permission: %v", p.Settled)
			}
		})
	}
}
