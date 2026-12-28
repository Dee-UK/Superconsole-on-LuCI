//go:build operatortool

package mc7510

import (
	"bufio"
	"bytes"
	"context"
	_ "embed"
	"encoding/hex"
	"errors"
	"fmt"
	"math"
	"modemctl/core"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"
)

//go:embed network-scan-native.aarch64
var directScanHelper []byte

type directScanPhase struct {
	core.NetworkScanPhase
	Cells      []core.NetworkScanCell
	Settled    bool
	NotStarted bool
}

func directScanStage(dir string) string {
	return `set -eu
 test "$(id -u)" = 0
 test "$(sha256sum /usr/bin/zte_topsw_nwinfo | cut -d ' ' -f1)" = ` + scanNWInfoP35Hash + ` || { echo 'Direct surveys currently require the reviewed network daemon; use Standard on other builds' >&2; exit 1; }
 test ! -e /tmp/modemctl-native-scan-unconfirmed || { echo 'Previous scan termination is unconfirmed; do not retry until investigated' >&2; exit 1; }
 test ! -e /tmp/mc7510-cellscan-deploy.lock || { echo 'Another scan or recovery is active' >&2; exit 1; }
 for f in /proc/[0-9]*/fd/*; do
  t=$(readlink "$f" 2>/dev/null || true)
  test "$t" != /dev/ttyCMIPC6 || { echo 'Native modem channel is already in use' >&2; exit 1; }
 done
 umask 077
 mkdir ` + dir + `
 cat /proc/sys/kernel/random/boot_id > ` + dir + `/boot-id
 cat > ` + dir + `/scan
 chmod 700 ` + dir + `/scan
`
}

func (d *driver) runDirectScanPhase(cfg Config, mask uint32, seconds int, stop <-chan struct{}, evidence string) (p directScanPhase) {
	cfg.scanDedicated = true
	p.RAT = "LTE"
	if mask == 128 {
		p.RAT = "NR"
	}
	p.Seconds = seconds
	p.Outcome = "failed"
	began := time.Now()
	defer func() { p.Elapsed = int(time.Since(began).Seconds()) }()
	fail := func(err error) { p.Error = err.Error(); p.Outcome = "failed" }
	if (mask != 4 && mask != 128) || seconds < 1 || seconds > 120 {
		fail(errors.New("invalid direct scan parameters"))
		return
	}
	if err := os.MkdirAll(evidence, 0700); err != nil {
		fail(err)
		return
	}
	dir := "/tmp/modemctl-direct-" + core.RandomHex(12)
	if _, err := sshExec(cfg, directScanStage(dir), directScanHelper, 20*time.Second, true); err != nil {
		fail(err)
		return
	}
	defer func() {
		if !p.Settled && !p.NotStarted {
			_ = os.WriteFile(filepath.Join(evidence, "remote-path.txt"), []byte(dir), 0600)
			return
		}
		_, _ = sshExec(cfg, "rm -f "+dir+"/scan "+dir+"/result.log "+dir+"/helper.log "+dir+"/boot-id "+dir+"/cancel-launch; rmdir "+dir, nil, 10*time.Second, true)
	}()
	if scanStopped(stop) {
		p.FinishReason = "stopped"
		p.Outcome = "stopped"
		return
	}
	ctx, cancel := context.WithTimeout(context.Background(), time.Duration(seconds+25)*time.Second)
	defer cancel()
	// The directory lock also excludes the old instrumented-daemon scanner.
	remote := `set -e; mkdir /tmp/mc7510-cellscan-deploy.lock; touch /tmp/mc7510-cellscan-deploy.lock/native-owner; trap 'rm -f /tmp/mc7510-cellscan-deploy.lock/native-owner; rmdir /tmp/mc7510-cellscan-deploy.lock' EXIT; ` + fmt.Sprintf("test ! -e %s/cancel-launch || exit 1; set +e; %s/scan %d %d >%s/result.log 2>%s/helper.log; rc=$?; cat %s/result.log; cat %s/helper.log >&2; exit $rc", dir, dir, mask, seconds, dir, dir, dir, dir)
	cmd := exec.CommandContext(ctx, "ssh", sshArgs(cfg, remote, 8)...)
	hideConsole(cmd)
	cmd.WaitDelay = 2 * time.Second
	in, err := cmd.StdinPipe()
	if err != nil {
		fail(err)
		return
	}
	out, err := cmd.StdoutPipe()
	if err != nil {
		fail(err)
		return
	}
	var stderr bytes.Buffer
	cmd.Stderr = &stderr
	if err = cmd.Start(); err != nil {
		fail(err)
		return
	}
	finished := make(chan struct{})
	go func() {
		select {
		case <-stop:
			_ = in.Close()
		case <-finished:
		}
	}()
	// Some Dropbear sessions retain output until EOF even after helper exit.
	eof := time.AfterFunc(time.Duration(seconds+10)*time.Second, func() { _ = in.Close() })
	defer eof.Stop()
	scanner := bufio.NewScanner(out)
	scanner.Buffer(make([]byte, 16384), 140000)
	var scanRaw, cancelRaw []byte
	var parseErr error
	settledLine := ""
	consume := func(line string) {
		switch {
		case strings.HasPrefix(line, "FINISH "):
			p.FinishReason = "timeout"
			if strings.TrimPrefix(line, "FINISH ") == "stopped" {
				p.FinishReason = "connection_lost"
			}
			if scanStopped(stop) {
				p.FinishReason = "stopped"
			}
		case strings.HasPrefix(line, "SCAN "):
			scanRaw, err = hex.DecodeString(line[5:])
			if err != nil {
				parseErr = errors.Join(parseErr, err)
			}
		case strings.HasPrefix(line, "CANCEL "):
			cancelRaw, err = hex.DecodeString(line[7:])
			if err != nil {
				parseErr = errors.Join(parseErr, err)
			}
		case strings.HasPrefix(line, "SETTLED "):
			settledLine = line
			_ = in.Close()
		}
	}
	for scanner.Scan() {
		consume(scanner.Text())
	}
	readErr := scanner.Err()
	_ = in.Close()
	waitErr := cmd.Wait()
	close(finished)
	// The helper retains output even if its SSH stream disappears. Read only;
	// never issue another RF request to compensate for lost transport.
	recoveredTransport := false
	if len(scanRaw) == 0 || (waitErr != nil && settledLine == "") {
		until := began.Add(time.Duration(seconds+30) * time.Second)
		for time.Now().Before(until) {
			saved, e := sshExec(cfg, "cat "+dir+"/result.log 2>/dev/null || { touch "+dir+"/cancel-launch && test -s "+dir+"/boot-id && test \"$(cat /proc/sys/kernel/random/boot_id)\" = \"$(cat "+dir+"/boot-id)\" && test ! -e "+dir+"/result.log && test ! -e /tmp/modemctl-native-scan-unconfirmed && test ! -e /tmp/mc7510-cellscan-deploy.lock && echo NOT_STARTED; }", nil, 5*time.Second, true)
			if e == nil && strings.TrimSpace(string(saved)) == "NOT_STARTED" {
				p.NotStarted = true
				break
			}
			if e == nil && bytes.Contains(saved, []byte("SETTLED ")) {
				scanRaw, cancelRaw = nil, nil
				p.FinishReason = ""
				parseErr = nil
				for _, line := range strings.Split(string(saved), "\n") {
					consume(line)
				}
				recoveredTransport = waitErr != nil
				waitErr = nil
				readErr = nil
				break
			}
			time.Sleep(time.Second)
		}
	}
	if recoveredTransport {
		d.scanMu.Lock()
		d.scanState.Warnings = append(d.scanState.Warnings, "SSH was interrupted; the saved modem response was recovered and checked.")
		d.scanMu.Unlock()
	}
	_ = os.WriteFile(filepath.Join(evidence, "transport.txt"), []byte(stderr.String()), 0600)
	for name, raw := range map[string][]byte{"native-response.bin": scanRaw, "native-cancel.bin": cancelRaw} {
		if len(raw) > 0 {
			if err := os.WriteFile(filepath.Join(evidence, name), raw, 0600); err != nil {
				parseErr = errors.Join(parseErr, err)
			}
		}
	}
	var status uint32
	if p.NotStarted {
		p.FinishReason = "not_started"
		fail(errors.New("SSH connection failed before the scan started"))
		return
	}
	if len(scanRaw) == 0 {
		fail(fmt.Errorf("SSH ended before a scan response was received; termination could not be verified: %s", sshFailureDetail(stderr.String(), waitErr)))
		return
	}
	p.Cells, status, err = core.DecodeNativeNetworkScan(scanRaw)
	if err == nil {
		p.Status = &status
	} else {
		parseErr = errors.Join(parseErr, err)
	}
	if p.FinishReason != "" || len(cancelRaw) != 0 {
		code, e := core.NativeNetworkScanStatus(cancelRaw)
		if e != nil || code != 0 || p.FinishReason == "" {
			parseErr = errors.Join(parseErr, errors.New("cancellation acknowledgement missing or invalid"))
		}
	}
	if parseErr != nil || readErr != nil || waitErr != nil || p.Status == nil || settledLine != fmt.Sprintf("SETTLED %d", status) || status > 1 {
		fail(fmt.Errorf("direct scan did not complete successfully: %w", errors.Join(parseErr, readErr, waitErr, fmt.Errorf("modem result received=%t status=%d; %s", p.Status != nil, status, strings.TrimSpace(stderr.String())))))
		return
	}
	if status == 1 && p.FinishReason == "" && len(cancelRaw) == 0 {
		p.FinishReason = "modem"
	}
	p.Settled = true
	p.Outcome = core.ScanOutcome(p.FinishReason, status, true, len(p.Cells))
	return
}

func mergeDirectCells(old, fresh []core.NetworkScanCell) []core.NetworkScanCell {
	index := map[string]int{}
	key := func(c core.NetworkScanCell) string {
		return fmt.Sprintf("%s/%d/%d/%d/%s/%s", c.RAT, c.Band, c.ARFCN, c.PCI, c.CellID, c.PLMN)
	}
	for i, c := range old {
		index[key(c)] = i
	}
	for _, c := range fresh {
		k := key(c)
		if i, ok := index[k]; ok {
			if math.IsNaN(old[i].RSRP) || (!math.IsNaN(c.RSRP) && c.RSRP > old[i].RSRP) {
				old[i] = c
			}
		} else {
			index[k] = len(old)
			old = append(old, c)
		}
	}
	return old
}

func (d *driver) runDirectSurvey(cfg Config, req core.NetworkScanRequest, backend string, stop <-chan struct{}) {
	d.runDetachedDirectSurvey(cfg, req, backend, stop)
}

func (d *driver) runDirectSurveyWith(req core.NetworkScanRequest, backend string, stop <-chan struct{}, dir string, run func(uint32, int, string) directScanPhase, recovery func() string) {
	start := time.Now()
	deadline := start.Add(time.Duration(req.Seconds) * time.Second)
	cells := []core.NetworkScanCell{}
	phases := []core.NetworkScanPhase{}
	outcome := "completed"
	reason := ""
	errText := ""
	publish := func() {
		d.scanMu.Lock()
		d.scanState.Cells = append([]core.NetworkScanCell(nil), cells...)
		d.scanState.Phases = append([]core.NetworkScanPhase(nil), phases...)
		d.scanState.Counts = core.CountScanCells(cells)
		d.scanMu.Unlock()
	}
	masks := []uint32{4, 128}
	if req.RAT == 1 {
		masks = []uint32{128}
	}
	if req.RAT == 2 {
		masks = []uint32{4}
	}
	nextMask, startFailures := 0, 0
	for attempt := 0; ; attempt++ {
		if scanStopped(stop) {
			reason = "stopped"
			break
		}
		left := int(time.Until(deadline).Seconds())
		if left < 1 {
			reason = "timeout"
			break
		}
		if backend != "accumulate" && nextMask >= len(masks) {
			break
		}
		secs := 10
		if backend != "accumulate" {
			if share := left / (len(masks) - nextMask); share < secs {
				secs = share
			}
			if secs < 1 {
				reason = "timeout"
				break
			}
		}
		if backend == "accumulate" {
			secs = 10
		}
		if left < secs {
			secs = left
		}
		mask := masks[nextMask%len(masks)]
		rat := "LTE"
		if mask == 128 {
			rat = "NR"
		}
		d.scanMu.Lock()
		d.scanState.Phase = "scanning " + rat
		d.scanState.Message = fmt.Sprintf("%s survey · attempt %d", rat, attempt+1)
		d.scanMu.Unlock()
		p := run(mask, secs, filepath.Join(dir, fmt.Sprintf("%03d-%s", attempt, strings.ToLower(rat))))
		phases = append(phases, p.NetworkScanPhase)
		cells = mergeDirectCells(cells, p.Cells)
		publish()
		if p.NotStarted && startFailures < 2 && !scanStopped(stop) && time.Until(deadline) > 5*time.Second {
			startFailures++
			d.scanMu.Lock()
			d.scanState.Message = "Reconnecting — previous attempt did not start"
			d.scanState.Warnings = append(d.scanState.Warnings, "An SSH launch failed before scanning; retrying the same radio after verifying no scan started.")
			d.scanMu.Unlock()
			select {
			case <-stop:
			case <-time.After(3 * time.Second):
			}
			continue
		}
		nextMask++
		startFailures = 0
		if p.Error != "" || !p.Settled {
			errText = p.Error
			if errText == "" {
				errText = "Scan termination unconfirmed; no further scan started"
			}
			break
		}
		if p.Status == nil || *p.Status != 0 {
			outcome = "partial"
		}
		if backend == "accumulate" {
			select {
			case <-stop:
			case <-time.After(time.Second):
			}
		}
	}
	if reason != "" {
		outcome = "partial"
		if len(cells) == 0 {
			outcome = "timed_out"
			if reason == "stopped" {
				outcome = "stopped"
			}
		}
	}
	if errText != "" {
		outcome = "failed"
		if len(cells) > 0 {
			outcome = "partial"
		}
	}
	recovered := "not_started"
	if len(phases) > 0 {
		d.scanMu.Lock()
		d.scanState.Phase = "checking connection"
		d.scanMu.Unlock()
		recovered = recovery()
	}
	d.scanMu.Lock()
	s := &d.scanState
	s.Running = false
	s.Stopping = false
	s.Phase = "finished"
	s.Outcome = outcome
	s.FinishReason = reason
	s.Error = errText
	s.Recovery = recovered
	s.Finished = time.Now().Format(time.RFC3339)
	s.Elapsed = int(time.Since(start).Seconds())
	s.EvidencePath = dir
	s.Message = fmt.Sprintf("Survey finished · %d attempts", len(phases))
	if backend == "accumulate" {
		s.Warnings = append(s.Warnings, "Signal readings are the strongest observed during this survey.")
	}
	snapshot := *s
	d.scanMu.Unlock()
	if err := core.SaveNetworkScan(dir, snapshot); err != nil {
		d.scanMu.Lock()
		d.scanState.Error = errors.Join(errors.New(errText), fmt.Errorf("save survey: %w", err)).Error()
		d.scanMu.Unlock()
	}
}
