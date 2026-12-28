//go:build operatortool

package mc7510

import (
	"bufio"
	_ "embed"
	"encoding/hex"
	"errors"
	"fmt"
	"modemctl/core"
	"os"
	"path/filepath"
	"strings"
	"time"
)

//go:embed modem/network-scan-worker.sh
var directWorkerScript []byte

type workerSnapshot struct {
	State  string
	Phases []directScanPhase
}

// Parse only atomically published phases. A missing completion marker never
// becomes success, and the cancel acknowledgement is distinct from the result.
func parseWorkerSnapshot(data []byte) (s workerSnapshot, err error) {
	if len(data) > 32<<20 {
		return s, errors.New("oversized survey response")
	}
	lines := bufio.NewScanner(strings.NewReader(string(data)))
	lines.Buffer(make([]byte, 4096), 140000)
	var p *directScanPhase
	var raw, cancel []byte
	settled := ""
	rc := 0
	boot := false
	for lines.Scan() {
		line := lines.Text()
		switch {
		case line == "BOOT_OK":
			boot = true
		case strings.HasPrefix(line, "STATE "):
			s.State = strings.TrimPrefix(line, "STATE ")
		case strings.HasPrefix(line, "PHASE "):
			if p != nil {
				return s, errors.New("nested survey phase")
			}
			var mask, seconds, elapsed int
			var index string
			if n, e := fmt.Sscanf(line, "PHASE %s %d %d %d %d", &index, &mask, &seconds, &elapsed, &rc); e != nil || n != 5 || index != fmt.Sprintf("%03d", len(s.Phases)) || (mask != 4 && mask != 128) || seconds < 1 || seconds > 600 || elapsed < 0 {
				return s, errors.New("invalid survey phase metadata")
			}
			p = &directScanPhase{NetworkScanPhase: core.NetworkScanPhase{RAT: "LTE", Seconds: seconds, Elapsed: elapsed}}
			if mask == 128 {
				p.RAT = "NR"
			}
			raw, cancel = nil, nil
			settled = ""
		case line == "END_PHASE":
			if p == nil {
				return s, errors.New("unexpected survey phase end")
			}
			cells, status, e := core.DecodeNativeNetworkScan(raw)
			if e != nil {
				p.Error = "Missing or invalid original scan response: " + e.Error()
				p.Outcome = "failed"
				s.Phases = append(s.Phases, *p)
				p = nil
				continue
			}
			p.Cells = cells
			p.Status = &status
			if status > 2 || settled != fmt.Sprintf("SETTLED %d", status) {
				p.Error = "Scan termination could not be verified"
			}
			if p.FinishReason != "" || len(cancel) != 0 {
				c, e := core.NativeNetworkScanStatus(cancel)
				if e != nil || c != 0 || p.FinishReason == "" {
					p.Error = "Cancellation acknowledgement missing or invalid"
				}
			}
			if status == 1 && p.FinishReason == "" && len(cancel) == 0 {
				p.FinishReason = "modem"
			}
			p.Settled = p.Error == ""
			if rc != 0 || status == 2 {
				p.Error = "Modem scan failed"
			}
			p.Outcome = core.ScanOutcome(p.FinishReason, status, p.Settled, len(cells))
			if p.Error != "" {
				p.Outcome = "failed"
			}
			s.Phases = append(s.Phases, *p)
			p = nil
		case strings.HasPrefix(line, "SCAN "):
			if p == nil || raw != nil {
				return s, errors.New("unexpected original scan response")
			}
			raw, err = hex.DecodeString(line[5:])
			if err != nil {
				return s, err
			}
		case strings.HasPrefix(line, "CANCEL "):
			if p == nil || cancel != nil {
				return s, errors.New("unexpected cancellation response")
			}
			cancel, err = hex.DecodeString(line[7:])
			if err != nil {
				return s, err
			}
		case strings.HasPrefix(line, "FINISH "):
			if p == nil {
				return s, errors.New("unexpected finish reason")
			}
			p.FinishReason = strings.TrimPrefix(line, "FINISH ")
			if p.FinishReason != "timeout" && p.FinishReason != "stopped" {
				return s, errors.New("invalid finish reason")
			}
		case strings.HasPrefix(line, "SETTLED "):
			settled = line
		case line == "STARTED":
		default:
			return s, fmt.Errorf("unexpected survey output: %.100s", line)
		}
	}
	if e := lines.Err(); e != nil {
		return s, e
	}
	if !boot || strings.TrimSpace(s.State) == "" || p != nil {
		return s, errors.New("incomplete survey snapshot or changed modem boot")
	}
	return s, nil
}

func workerReadCommand(dir string, stop bool) string {
	cmd := "set -eu; cd " + dir + `; test "$(cat boot-id)" = "$(cat /proc/sys/kernel/random/boot_id)"; echo BOOT_OK; `
	if stop {
		cmd += "touch stop; "
	}
	// Snapshot state before phase files: a racing new completion may appear with
	// an older running state, never terminal state without its saved results.
	return cmd + `printf 'STATE '; if test -f state; then cat state; else echo starting; fi
 for f in [0-9][0-9][0-9].meta; do
  test -f "$f" || continue
  n=${f%.meta}
  printf 'PHASE %s ' "$n"; cat "$f"
  cat "$n.result"
  echo END_PHASE
 done`
}

func (d *driver) runDetachedDirectSurvey(cfg Config, req core.NetworkScanRequest, backend string, stop <-chan struct{}) {
	cfg.scanDedicated = true
	began := time.Now()
	evidence := filepath.Join(dataDir(), "scans", began.UTC().Format("20060102T150405Z")+"-"+core.RandomHex(4))
	remote := "/tmp/modemctl-survey-" + core.RandomHex(12)
	d.runDetachedDirectSurveyWith(req, backend, stop, evidence, remote, func(command string, input []byte, timeout time.Duration) ([]byte, error) {
		return sshExec(cfg, command, input, timeout, true)
	})
}

func (d *driver) runDetachedDirectSurveyWith(req core.NetworkScanRequest, backend string, stop <-chan struct{}, evidence, remote string, rpc func(string, []byte, time.Duration) ([]byte, error)) {
	began := time.Now()
	cells := []core.NetworkScanCell{}
	phases := []core.NetworkScanPhase{}
	errorText, reason, recovery := "", "", "unverified"
	outcome := "failed"
	// Always retain the job identity: lost SSH does not imply a failed launch.
	finish := func() {
		d.scanMu.Lock()
		s := &d.scanState
		s.Running = false
		s.Stopping = false
		s.Phase = "finished"
		s.Error = errorText
		s.Cells = cells
		s.Phases = phases
		s.Counts = core.CountScanCells(cells)
		s.Outcome = outcome
		s.FinishReason = reason
		s.Recovery = recovery
		s.Finished = time.Now().Format(time.RFC3339)
		s.Elapsed = int(time.Since(began).Seconds())
		s.EvidencePath = evidence
		s.Message = fmt.Sprintf("Survey finished · %d attempts", len(phases))
		if errorText != "" && len(cells) > 0 {
			s.Outcome = "partial"
		}
		if backend == "accumulate" {
			s.Warnings = append(s.Warnings, "Signal readings are the strongest observed during this survey.")
		}
		snapshot := *s
		d.scanMu.Unlock()
		if e := core.SaveNetworkScan(evidence, snapshot); e != nil {
			d.scanMu.Lock()
			d.scanState.Error = errors.Join(errors.New(errorText), e).Error()
			d.scanMu.Unlock()
		}
	}
	defer finish()
	if req.Seconds < 1 || req.Seconds > 600 || req.RAT < 0 || req.RAT > 2 || (backend != "native" && backend != "complete" && backend != "accumulate") {
		errorText = "Invalid survey request"
		return
	}
	if e := os.MkdirAll(evidence, 0700); e != nil {
		errorText = e.Error()
		return
	}
	if e := os.WriteFile(filepath.Join(evidence, "remote-path.txt"), []byte(remote), 0600); e != nil {
		errorText = e.Error()
		return
	}
	if _, e := rpc(directScanStage(remote), directScanHelper, 20*time.Second); e != nil {
		errorText = e.Error()
		return
	}
	if _, e := rpc("cat > "+remote+"/worker.sh", directWorkerScript, 15*time.Second); e != nil {
		errorText = e.Error()
		return
	}
	if scanStopped(stop) {
		outcome = "stopped"
		reason = "stopped"
		recovery = "not_started"
		return
	}
	launched := time.Now()
	// Exactly one launch. The remote mkdir guard is additionally idempotent.
	_, launchErr := rpc(fmt.Sprintf("nohup sh %s/worker.sh %s %s %d %d </dev/null >%s/worker.log 2>&1 &", remote, remote, backend, req.RAT, req.Seconds, remote), nil, 10*time.Second)
	until := launched.Add(time.Duration(req.Seconds+90) * time.Second)
	hadLoss := launchErr != nil
	terminal := false
	for time.Now().Before(until) {
		stopped := scanStopped(stop)
		data, e := rpc(workerReadCommand(remote, stopped), nil, 8*time.Second)
		if e != nil {
			hadLoss = true
			d.scanMu.Lock()
			d.scanState.Phase = "reconnecting"
			d.scanState.Message = "Reconnecting to the existing survey — the modem keeps its own time limit"
			if stopped {
				d.scanState.Message = "Stop pending connection — the modem still enforces its time limit"
			}
			d.scanMu.Unlock()
		} else {
			s, e := parseWorkerSnapshot(data)
			if e != nil {
				errorText = "Cannot validate saved survey: " + e.Error()
				// Request Stop, never start another job to compensate for a bad response.
				_, _ = rpc(workerReadCommand(remote, true), nil, 8*time.Second)
				break
			}
			if e = os.WriteFile(filepath.Join(evidence, "worker-snapshot.txt"), data, 0600); e != nil {
				errorText = "Cannot save survey evidence: " + e.Error()
				_, _ = rpc(workerReadCommand(remote, true), nil, 8*time.Second)
				break
			}
			cells = nil
			phases = nil
			outcome = "completed"
			for _, p := range s.Phases {
				cells = mergeDirectCells(cells, p.Cells)
				phases = append(phases, p.NetworkScanPhase)
				if p.Status == nil || *p.Status != 0 {
					outcome = "partial"
				}
				if p.Error != "" {
					errorText = p.Error
				}
			}
			d.scanMu.Lock()
			d.scanState.Cells = append([]core.NetworkScanCell(nil), cells...)
			d.scanState.Phases = append([]core.NetworkScanPhase(nil), phases...)
			d.scanState.Counts = core.CountScanCells(cells)
			d.scanState.Phase = "scanning"
			d.scanState.Message = fmt.Sprintf("Survey running on modem · %d saved attempts", len(phases))
			if fields := strings.Fields(s.State); len(fields) == 3 && fields[0] == "running" {
				rat := "LTE"
				if fields[2] == "128" {
					rat = "NR"
				}
				d.scanState.Phase = "scanning " + rat
			}
			d.scanMu.Unlock()
			switch strings.Fields(s.State)[0] {
			case "running", "starting":
			case "completed":
				terminal = true
			case "modem_interrupted":
				terminal = true
				reason = "modem"
				outcome = "partial"
				if len(cells) == 0 {
					outcome = "stopped"
				}
				d.scanMu.Lock()
				d.scanState.Warnings = append(d.scanState.Warnings, "The modem reported an interrupted scan before the app requested cancellation. Saved cells are partial; no further radio scan was started.")
				d.scanMu.Unlock()
			case "stopped", "timeout", "attempt_limit":
				terminal = true
				reason = s.State
				outcome = "partial"
				if len(cells) == 0 {
					outcome = "timed_out"
					if reason == "stopped" {
						outcome = "stopped"
					}
				}
			default:
				terminal = true
				errorText = "Modem survey stopped: " + s.State
			}
			if terminal {
				break
			}
			if errorText != "" {
				_, _ = rpc(workerReadCommand(remote, true), nil, 8*time.Second)
				break
			}
		}
		// Do not spin once Stop is closed; each following poll delivers it again.
		time.Sleep(2 * time.Second)
	}
	if !terminal && errorText == "" {
		errorText = "Survey status could not be recovered. Saved results remain on the modem; no replacement scan was started."
	}
	if errorText != "" {
		outcome = "failed"
	}
	if terminal {
		if _, e := rpc(scanBaselineCommand(), nil, 40*time.Second); e == nil {
			recovery = "verified"
		}
	}
	if hadLoss {
		d.scanMu.Lock()
		d.scanState.Warnings = append(d.scanState.Warnings, "SSH was interrupted. The existing modem-side job was queried; no duplicate scan was launched.")
		d.scanMu.Unlock()
	}
	// After validated terminal retrieval, release temporary storage. The complete
	// snapshot was saved locally first. Uncertain/failed jobs retain evidence.
	if terminal && errorText == "" {
		_, _ = rpc("cd "+remote+`; test -f state; case "$(cat state)" in completed|stopped|timeout|attempt_limit) ;; *) exit 1;; esac; rm -f scan worker.sh worker.log boot-id state state.new hold stop [0-9][0-9][0-9].result [0-9][0-9][0-9].meta [0-9][0-9][0-9].timing; rmdir launched; cd /; rmdir `+remote, nil, 8*time.Second)
	}
}
