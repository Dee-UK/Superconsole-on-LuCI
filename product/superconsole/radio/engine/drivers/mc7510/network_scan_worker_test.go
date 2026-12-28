//go:build operatortool

package mc7510

import (
	"encoding/binary"
	"encoding/hex"
	"errors"
	"modemctl/core"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
	"time"
)

func workerFixture(t *testing.T, natural bool) string {
	t.Helper()
	raw, e := os.ReadFile("../../core/testdata/mc7510-p35-direct-lte-partial.bin")
	if e != nil {
		t.Fatal(e)
	}
	if natural {
		found := false
		for i := 16; i+4 <= len(raw); {
			tag := binary.LittleEndian.Uint16(raw[i:])
			n := int(binary.LittleEndian.Uint16(raw[i+2:]))
			if tag == 0 && n == 4 {
				raw[i+4] = 0
				found = true
				break
			}
			if tag&0x8000 != 0 && n == 0 {
				i += 16
			} else {
				i += (n + 4 + 7) &^ 7
			}
		}
		if !found {
			t.Fatal("fixture status missing")
		}

		return "STARTED\nSCAN " + hex.EncodeToString(raw) + "\nSETTLED 0\n"
	}
	return "STARTED\nFINISH timeout\nCANCEL 841954240000000010004c04414208000000040000000000\nSCAN " + hex.EncodeToString(raw) + "\nSETTLED 1\n"
}
func TestWorkerSnapshotValidation(t *testing.T) {
	for _, natural := range []bool{false, true} {
		s, e := parseWorkerSnapshot([]byte("BOOT_OK\nSTATE completed\nPHASE 000 4 300 137 0\n" + workerFixture(t, natural) + "END_PHASE\n"))
		if e != nil || len(s.Phases) != 1 || !s.Phases[0].Settled || len(s.Phases[0].Cells) != 35 {
			t.Fatalf("%+v %v", s, e)
		}
		want := "partial"
		if natural {
			want = "completed"
		}
		if s.Phases[0].Outcome != want {
			t.Fatal(s.Phases[0])
		}
	}
	input := "BOOT_OK\nSTATE completed\nPHASE 000 4 10 10 0\n" + workerFixture(t, false) + "END_PHASE\n"
	bad := strings.Replace(input, "CANCEL 841954240000000010004c04414208000000040000000000\n", "", 1)
	s, e := parseWorkerSnapshot([]byte(bad))
	if e != nil || s.Phases[0].Settled || s.Phases[0].Error == "" {
		t.Fatalf("accepted unacknowledged abort %+v %v", s, e)
	}
	for _, bad := range []string{strings.Replace(input, "BOOT_OK\n", "", 1), strings.TrimSuffix(input, "END_PHASE\n"), strings.Replace(input, "PHASE 000", "PHASE 001", 1), "BOOT_OK\nSTATE \n"} {
		if _, e := parseWorkerSnapshot([]byte(bad)); e == nil {
			t.Fatal("accepted incomplete snapshot")
		}
	}
	// A failed NR attempt must not erase an earlier LTE confirmation.
	s, e = parseWorkerSnapshot([]byte(strings.Replace(input, "STATE completed", "STATE failed 1", 1) + "PHASE 001 128 10 8 8\nSTARTED\nEND_PHASE\n"))
	if e != nil || len(s.Phases) != 2 || len(s.Phases[0].Cells) != 35 || s.Phases[1].Settled || s.Phases[1].Error == "" {
		t.Fatalf("lost LTE: %+v %v", s, e)
	}
}

func TestDetachedSurveyLostLaunchReplyDoesNotRelaunch(t *testing.T) {
	d := &driver{}
	launches, polls := 0, 0
	snap := []byte("BOOT_OK\nSTATE completed\nPHASE 000 4 300 137 0\n" + workerFixture(t, true) + "END_PHASE\n")
	d.runDetachedDirectSurveyWith(core.NetworkScanRequest{RAT: 2, Seconds: 300}, "complete", make(chan struct{}), t.TempDir(), "/tmp/test-worker", func(cmd string, in []byte, timeout time.Duration) ([]byte, error) {
		if strings.HasPrefix(cmd, "nohup ") {
			launches++
			return nil, errors.New("launch reply lost")
		}
		if strings.Contains(cmd, "echo BOOT_OK") {
			polls++
			if polls == 1 {
				return nil, errors.New("router failover")
			}
			return snap, nil
		}
		return []byte("ok"), nil
	})
	if launches != 1 || polls != 2 || d.scanState.Error != "" || d.scanState.Outcome != "completed" || len(d.scanState.Cells) != 35 || len(d.scanState.Warnings) != 1 {
		t.Fatalf("launches=%d polls=%d state=%+v", launches, polls, d.scanState)
	}
}
func TestDetachedSurveyStopIsSentToExistingJob(t *testing.T) {
	d := &driver{}
	stop := make(chan struct{})
	launches := 0
	sent := false
	snap := []byte("BOOT_OK\nSTATE stopped\nPHASE 000 4 300 10 0\n" + strings.Replace(workerFixture(t, false), "FINISH timeout", "FINISH stopped", 1) + "END_PHASE\n")
	d.runDetachedDirectSurveyWith(core.NetworkScanRequest{RAT: 0, Seconds: 300}, "complete", stop, t.TempDir(), "/tmp/test-worker", func(cmd string, in []byte, timeout time.Duration) ([]byte, error) {
		if strings.HasPrefix(cmd, "nohup ") {
			launches++
			close(stop)
		}
		if strings.Contains(cmd, "echo BOOT_OK") {
			sent = strings.Contains(cmd, "touch stop;")
			return snap, nil
		}
		return nil, nil
	})
	if launches != 1 || !sent || d.scanState.FinishReason != "stopped" || len(d.scanState.Cells) != 35 {
		t.Fatalf("%+v", d.scanState)
	}
}

func TestWorkerShellSequenceAndGuardsOffline(t *testing.T) {
	if runtime.GOOS == "windows" {
		t.Skip("POSIX worker simulation")
	}
	for _, scenario := range []string{"complete", "stop", "failure", "modem"} {
		t.Run(scenario, func(t *testing.T) {
			stopFirst := scenario == "stop"
			failFirst := scenario == "failure"
			modemFirst := scenario == "modem"
			root := t.TempDir()
			job := filepath.Join(root, "job")
			os.Mkdir(job, 0700)
			boot := filepath.Join(root, "boot")
			os.WriteFile(boot, []byte("test-boot\n"), 0600)
			os.WriteFile(filepath.Join(job, "boot-id"), []byte("test-boot\n"), 0600)
			script := strings.ReplaceAll(string(directWorkerScript), "/tmp/mc7510-cellscan-deploy.lock", filepath.Join(root, "lock"))
			script = strings.ReplaceAll(script, "/tmp/modemctl-native-scan-unconfirmed", filepath.Join(root, "unconfirmed"))
			script = strings.ReplaceAll(script, "/proc/sys/kernel/random/boot_id", boot)
			script = strings.ReplaceAll(script, "cut -d . -f1 /proc/uptime", "date +%s")
			// Never inspect a real modem channel in this local worker test.
			script = strings.ReplaceAll(script, "/dev/ttyCMIPC6", filepath.Join(root, "nonexistent-channel"))
			runner := filepath.Join(job, "worker.sh")
			os.WriteFile(runner, []byte(script), 0700)
			fake := "#!/bin/sh\necho \"$1 $2\" >> calls\necho STARTED\necho 'SETTLED 0'\n"
			if modemFirst {
				fake = strings.Replace(fake, "SETTLED 0", "SETTLED 1", 1)
			}
			if stopFirst {
				fake += "touch stop\n"
			}
			if failFirst {
				fake += "exit 8\n"
			}
			os.WriteFile(filepath.Join(job, "scan"), []byte(fake), 0700)
			run := func() {
				t.Helper()
				out, e := exec.Command("sh", runner, job, "complete", "0", "60").CombinedOutput()
				if e != nil && !failFirst {
					t.Fatalf("%v: %s", e, out)
				}
			}
			run()
			run() // Identical launch is an idempotent no-op.
			b, _ := os.ReadFile(filepath.Join(job, "calls"))
			calls := strings.Fields(string(b))
			want := 4
			if stopFirst || failFirst || modemFirst {
				want = 2
			}
			if len(calls) != want || calls[0] != "4" || calls[1] != "30" {
				t.Fatalf("bad calls %q", b)
			}
			if !stopFirst && !failFirst && !modemFirst && calls[2] != "128" {
				t.Fatalf("did not alternate: %q", b)
			}
			state, _ := os.ReadFile(filepath.Join(job, "state"))
			expected := "completed\n"
			if stopFirst {
				expected = "stopped\n"
			}
			if failFirst {
				expected = "failed 0\n"
			}
			if modemFirst {
				expected = "modem_interrupted\n"
			}
			if string(state) != expected {
				t.Fatalf("state %q", state)
			}
			if _, e := os.Stat(filepath.Join(root, "lock")); !os.IsNotExist(e) {
				t.Fatal("worker lock not released")
			}
			if _, e := os.Stat(filepath.Join(job, "000.meta")); e != nil {
				t.Fatal("missing saved phase")
			}
		})
	}
}

func TestWorkerCapturedNaturalLTEAndNR(t *testing.T) {
	data := "BOOT_OK\nSTATE completed\n"
	for i, rat := range []string{"lte", "nr"} {
		raw, e := os.ReadFile("testdata/ukl-natural-" + rat + ".bin")
		if e != nil {
			t.Fatal(e)
		}
		header := "PHASE 000 4 300 137 0\n"
		if i == 1 {
			header = "PHASE 001 128 453 178 0\n"
		}
		data += header + "STARTED\nSCAN " + hex.EncodeToString(raw) + "\nSETTLED 0\nEND_PHASE\n"
	}
	s, e := parseWorkerSnapshot([]byte(data))
	if e != nil {
		t.Fatal(e)
	}
	if len(s.Phases) != 2 || s.Phases[0].Outcome != "completed" || s.Phases[1].Outcome != "completed" {
		t.Fatalf("%+v", s)
	}
	counts := core.CountScanCells(append(s.Phases[0].Cells, s.Phases[1].Cells...))
	if counts.LTE != 23 || counts.NR != 12 {
		t.Fatal(counts)
	}
}

func TestDetachedSurveyRejectsBadPhaseAndStopsWorker(t *testing.T) {
	d := &driver{}
	stopSent := false
	launches := 0
	data := []byte("BOOT_OK\nSTATE running 1 128\nPHASE 000 4 10 10 0\nSTARTED\nEND_PHASE\n")
	d.runDetachedDirectSurveyWith(core.NetworkScanRequest{RAT: 0, Seconds: 120}, "native", make(chan struct{}), t.TempDir(), "/tmp/test-worker", func(cmd string, in []byte, timeout time.Duration) ([]byte, error) {
		if strings.HasPrefix(cmd, "nohup ") {
			launches++
		}
		if strings.Contains(cmd, "echo BOOT_OK") {
			if strings.Contains(cmd, "touch stop;") {
				stopSent = true
			}
			return data, nil
		}
		return nil, nil
	})
	if !stopSent || launches != 1 || d.scanState.Error == "" {
		t.Fatalf("stop=%t launches=%d state=%+v", stopSent, launches, d.scanState)
	}
}

func TestWorkerCapturedUnsolicitedInterruption(t *testing.T) {
	b, e := os.ReadFile("testdata/ukl-unsolicited-interruption.txt")
	if e != nil {
		t.Fatal(e)
	}
	s, e := parseWorkerSnapshot(b)
	if e != nil {
		t.Fatal(e)
	}
	if len(s.Phases) != 2 {
		t.Fatal(s)
	}
	for _, p := range s.Phases {
		if !p.Settled || p.Error != "" || p.Status == nil || *p.Status != 1 || p.FinishReason != "modem" {
			t.Fatalf("wrong interruption classification: %+v", p)
		}
	}
	if core.CountScanCells(s.Phases[0].Cells).LTE != 22 || len(s.Phases[1].Cells) != 0 {
		t.Fatal("lost captured measurements")
	}
}
