//go:build operatortool

package mc7510

import (
	"archive/tar"
	"bufio"
	"bytes"
	"context"
	_ "embed"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"modemctl/core"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"time"
)

//go:embed network-scan.so
var networkScanLibrary []byte

//go:embed network-scan-bound.aarch64
var networkScanBound []byte

//go:embed modem/guardian.sh
var scanGuardian []byte

//go:embed modem/emergency.sh
var scanEmergency []byte

//go:embed modem/restore.sh
var scanRestore []byte

//go:embed modem/relaunch.sh
var scanRelaunch []byte

//go:embed modem/stream.sh
var scanStream []byte

const scanRemoteDir = "/tmp/mc7510-cellscan-controlled"
const scanNWInfoHash = "46403feb1868e9d021dcb713a602754ce6faee1e8af41846486f5920305815e8"
const scanNWInfoP35Hash = "9ec79cc50785b3e1325d5b65f033e7cc3b830ee78c5789b84ff48afccb051bfa"
const scanUboxP38Hash = "c13f217fc407c1836ae4a8960f34b545e53ccd5aa95309c9409b126d0db5506f"
const scanUboxP35Hash = "17cf52d451037ce79b3f3f85af68a058d33a0ec4351538d7d2654bf22d677b4d"
const scanMIPCHash = "c1bbb7d0e8df874715f2551256b1d0d496a0a71e7d9e084f283777388a9b0e36"

type mcScanStatus struct {
	Phase        int    `json:"phase"`
	Used         int    `json:"used"`
	ScanSeen     int    `json:"scan_seen"`
	ScanResult   uint32 `json:"scan_result"`
	CancelSeen   int    `json:"cancel_seen"`
	CancelResult uint32 `json:"cancel_result"`
	Dropped      uint32 `json:"dropped"`
	Window       int    `json:"window_seconds"`
	Mask         uint32 `json:"rat_mask"`
}

func (d *driver) apiNetworkScan(r *http.Request) (any, error) {
	d.scanMu.Lock()
	defer d.scanMu.Unlock()
	s := d.scanState
	if s.Running {
		s.Elapsed = core.ScanElapsed(s.Started)
	}
	s.Counts = core.CountScanCells(s.Cells)
	return s, nil
}
func (d *driver) apiNetworkScanStart(r *http.Request) (any, error) {
	var req struct {
		core.NetworkScanRequest
		Backend string `json:"backend"`
	}
	if err := core.DecodeBody(r, &req); err != nil {
		return nil, err
	}
	if err := req.Validate(); err != nil {
		return nil, err
	}
	if req.Backend == "" {
		req.Backend = "native"
	}
	if req.Backend != "sdk" && req.Backend != "native" && req.Backend != "accumulate" && req.Backend != "complete" {
		return nil, errors.New("choose Standard, Quick survey, Wait for completion or Accumulating survey")
	}
	cfg := d.conf()
	if !validSSHHost(cfg.SSHHost) {
		return nil, errors.New("configure an existing root SSH connection before scanning")
	}
	d.scanMu.Lock()
	defer d.scanMu.Unlock()
	if d.scanClosed {
		return nil, errors.New("modem connection closed")
	}
	if d.scanState.Running {
		return nil, errors.New("a network scan is already running")
	}
	stop := make(chan struct{})
	d.scanStop = stop
	d.scanState = core.NetworkScanState{Running: true, Message: "Preparing scan…", Phase: "preparing", Cells: []core.NetworkScanCell{}, Started: time.Now().Format(time.RFC3339), Seconds: req.Seconds, Recovery: "unverified"}
	d.scanState.Backend = req.Backend
	if req.Backend == "sdk" {
		go d.runNetworkScan(cfg, req.NetworkScanRequest, stop)
	} else {
		go d.runDirectSurvey(cfg, req.NetworkScanRequest, req.Backend, stop)
	}
	return d.scanState, nil
}
func (d *driver) stopNetworkScan() {
	d.scanMu.Lock()
	defer d.scanMu.Unlock()
	if d.scanState.Running && !d.scanState.Stopping {
		d.scanState.Stopping = true
		d.scanState.Message = "Stopping scan and checking recovery…"
		close(d.scanStop)
	}
}
func (d *driver) apiNetworkScanStop(r *http.Request) (any, error) {
	if err := core.RequirePOST(r); err != nil {
		return nil, err
	}
	d.stopNetworkScan()
	return d.apiNetworkScan(r)
}
func scanStopped(stop <-chan struct{}) bool {
	select {
	case <-stop:
		return true
	default:
		return false
	}
}
func (d *driver) runNetworkScan(cfg Config, req core.NetworkScanRequest, stop <-chan struct{}) {
	start := time.Now()
	// The stream keeps one connection while scanning; macOS/Linux also reuse it
	// for preparation and evidence retrieval. Windows OpenSSH lacks multiplexing.
	if runtime.GOOS != "windows" {
		if controlDir, e := os.MkdirTemp("/tmp", "mcscan-"); e == nil {
			cfg.scanControlPath = filepath.Join(controlDir, "s")
			defer func() {
				a := sshArgs(cfg, "", 5)
				a = append(a[:len(a)-3], "-O", "exit", "--", cfg.SSHHost)
				ctx, c := context.WithTimeout(context.Background(), 8*time.Second)
				defer c()
				cmd := exec.CommandContext(ctx, "ssh", a...)
				hideConsole(cmd)
				_ = cmd.Run()
				_ = os.RemoveAll(controlDir)
			}()
		}
	}
	deadline := start.Add(time.Duration(req.Seconds) * time.Second)
	outcome := "completed"
	finishReason := ""
	recovery := "unverified"
	var runErr error
	dir := filepath.Join(dataDir(), "scans", time.Now().UTC().Format("20060102T150405Z")+"-"+core.RandomHex(4))
	var cells []core.NetworkScanCell
	defer func() {
		d.scanMu.Lock()
		d.scanState.Running = false
		d.scanState.Stopping = false
		d.scanState.Cells = cells
		d.scanState.Outcome = outcome
		d.scanState.Phase = "finished"
		d.scanState.Recovery = recovery
		d.scanState.FinishReason = finishReason
		d.scanState.Finished = time.Now().Format(time.RFC3339)
		d.scanState.Elapsed = int(time.Since(start).Seconds())
		d.scanState.Counts = core.CountScanCells(cells)
		d.scanState.EvidencePath = dir
		if runErr != nil {
			d.scanState.Error = runErr.Error()
			d.scanState.Message = "Scan interrupted — check recovery status"
			if recovery == "not_started" {
				d.scanState.Message = "Scan not started — connection checks failed"
			}
			if len(cells) > 0 {
				d.scanState.Outcome = "partial"
			} else {
				d.scanState.Outcome = "failed"
			}
		} else {
			d.scanState.Message = core.NetworkScanMessage("Scan complete", finishReason, d.scanState.Counts.LTE+d.scanState.Counts.NR, req.Seconds)
		}
		snapshot := d.scanState
		d.scanMu.Unlock()
		if err := core.SaveNetworkScan(dir, snapshot); err != nil {
			d.scanMu.Lock()
			d.scanState.Error = "Could not save scan evidence: " + err.Error()
			d.scanMu.Unlock()
		}
	}()
	if runErr = os.MkdirAll(dir, 0700); runErr != nil {
		return
	}
	// Preserve each completed RAT before starting another. The deadline is shared
	// by the two phases; it is not silently doubled for an LTE+NR request.
	masks := []uint32{4, 128}
	if req.RAT == 1 {
		masks = []uint32{128}
	}
	if req.RAT == 2 {
		masks = []uint32{4}
	}
	for i, mask := range masks {
		if scanStopped(stop) {
			finishReason = "stopped"
			outcome = "stopped"
			finishReason = "stopped"
			return
		}
		seconds := scanPhaseBudget(time.Until(deadline), len(masks)-i)
		if seconds < 1 {
			finishReason = "timeout"
			outcome = "partial"
			if len(cells) == 0 {
				outcome = "timed_out"
			}
			return
		}
		phase := "LTE"
		if mask == 128 {
			phase = "NR"
		}
		d.scanMu.Lock()
		d.scanState.Phase = strings.ToLower(phase)
		d.scanState.Message = fmt.Sprintf("Scanning %s (%d of %d)…", phase, i+1, len(masks))
		d.scanMu.Unlock()
		var got []core.NetworkScanCell
		var natural bool
		var why string
		got, natural, recovery, why, runErr = d.runScanPhase(cfg, mask, seconds, stop, filepath.Join(dir, strings.ToLower(phase)))
		cells = append(cells, got...)
		d.scanMu.Lock()
		d.scanState.Cells = append([]core.NetworkScanCell(nil), cells...)
		d.scanState.Counts = core.CountScanCells(cells)
		d.scanState.Recovery = recovery
		d.scanMu.Unlock()
		if runErr != nil {
			return
		}
		if scanStopped(stop) {
			finishReason = "stopped"
			outcome = "stopped"
			if len(cells) > 0 {
				outcome = "partial"
			}
			return
		}
		if !natural {
			finishReason = why
			if finishReason == "" {
				finishReason = "modem"
			}
			outcome = "partial"
			if len(cells) == 0 {
				outcome = "timed_out"
			}
			return
		}
	}
}
func scanBundle() ([]byte, error) {
	var buf bytes.Buffer
	w := tar.NewWriter(&buf)
	files := map[string][]byte{"guardian.sh": scanGuardian, "emergency.sh": scanEmergency, "restore.sh": scanRestore, "relaunch.sh": scanRelaunch, "stream.sh": scanStream, "bound": networkScanBound, "library.so": networkScanLibrary}
	for name, b := range files {
		if err := w.WriteHeader(&tar.Header{Name: name, Mode: 0700, Size: int64(len(b))}); err != nil {
			return nil, err
		}
		if _, err := w.Write(b); err != nil {
			return nil, err
		}
	}
	if err := w.Close(); err != nil {
		return nil, err
	}
	return buf.Bytes(), nil
}

// Pin the reviewed firmware/daemon/event-loop combination, not just a model
// label. Both builds use the same MIPC library and timer ABI.
func scanCompatibilityCommand() string {
	// The scan hook depends on the host binaries, independently of the modem build.
	return `nwinfo=$(sha256sum /usr/bin/zte_topsw_nwinfo | cut -d ' ' -f1)
ubox=$(sha256sum /lib/libubox.so.20210516 | cut -d ' ' -f1)
case "$nwinfo:$ubox" in
 ` + scanNWInfoHash + `:` + scanUboxP38Hash + `|` + scanNWInfoP35Hash + `:` + scanUboxP35Hash + `) ;;
 *) echo 'Unverified network scan daemon and libubox pair' >&2; exit 1 ;;
esac
[ "$(sha256sum /usr/lib/libmipc_msg.so | cut -d ' ' -f1)" = ` + scanMIPCHash + ` ] || { echo 'Unverified network scan MIPC library' >&2; exit 1; }
`
}

func scanStageCommand(mask uint32, seconds int) string {
	return `set -e
D=` + scanRemoteDir + `
test "$(id -u)" = 0
test ! -e /tmp/modemctl-native-scan-unconfirmed || { echo 'Native scan termination is unresolved' >&2; exit 1; }
test ! -e /tmp/mc7510-cellscan-deploy.lock/native-owner || { echo 'A direct survey is active' >&2; exit 1; }
` + scanCompatibilityCommand() + `
if test -e "$D/scan-started"; then
 test "$(cat "$D/recovery" 2>/dev/null)" = recovered || { echo 'Previous scan recovery is unresolved; no new scan started' >&2; exit 1; }
 "$D/restore.sh"
fi
for task in guardian emergency; do
 if test -r "$D/$task.pid"; then
  gp=$(cat "$D/$task.pid")
  if test -r /proc/$gp/cmdline && test "$(tr '\000' '\n' < /proc/$gp/cmdline | sed -n '2p')" = "$D/$task.sh"; then
   echo 'Previous recovery guardian is still active; no new scan started' >&2; exit 1
  fi
 fi
done
for p in $(pidof zte_topsw_nwinfo); do ! grep -q libcellscan /proc/$p/maps || { echo 'Another instrumented daemon is active' >&2; exit 1; }; done
if test -d /tmp/mc7510-cellscan-deploy.lock; then
 if test ! -e "$D/scan-started" || test "$(cat "$D/recovery" 2>/dev/null)" = recovered; then
  rmdir /tmp/mc7510-cellscan-deploy.lock
 else echo 'Previous scan lock is unresolved' >&2; exit 1; fi
fi
mkdir /tmp/mc7510-cellscan-deploy.lock
rm -rf "$D"
umask 077; mkdir "$D"; tar -xf - -C "$D"
printf '*stock.environ\n*env-before\n*env-after\n' > "$D/exclude"
printf '` + strconv.Itoa(seconds) + `\n' > "$D/window"
printf '` + strconv.FormatUint(uint64(mask), 10) + `\n' > "$D/rat-mask"
cp "$D/library.so" /tmp/libcellscan_controlled.so
set +e
"$D/bound" 1 sleep 3
r=$?
set -e
test "$r" -eq 124`
}

// preflight+stage helper intentionally handles the expected deadline helper's
// 124 exit without hiding errors from the rest of the installation.
func stageScan(cfg Config, mask uint32, seconds int) error {
	if (mask != 4 && mask != 128) || seconds < 1 || seconds > 600 {
		return errors.New("invalid scan phase parameters")
	}
	bundle, err := scanBundle()
	if err != nil {
		return err
	}
	command := scanStageCommand(mask, seconds)
	_, err = sshExec(cfg, command, bundle, 35*time.Second, true)
	return err
}
func collectScan(cfg Config, dir string) error {
	out, err := sshExec(cfg, `D=`+scanRemoteDir+`; test -r "$D/exclude"; tar -czf - -X "$D/exclude" -C /tmp mc7510-cellscan-controlled`, nil, 25*time.Second, true)
	if err != nil {
		return err
	}
	if len(out) > 12<<20 {
		return errors.New("scan evidence archive exceeds bound")
	}
	return os.WriteFile(filepath.Join(dir, "device-evidence.tgz"), out, 0600)
}

// Check the starting connection before any scan helper is staged or armed.
// Give each failed prerequisite a useful message instead of a silent exit 1.
func scanBaselineCommand() string {
	return `set -e
registered=$(ubus -t10 call zwrt_zte_mdm.api run_at_process '{"cmd":"AT+CEREG?"}') || { echo 'Cannot read LTE registration; no scan started' >&2; exit 1; }
if ! printf '%s\n' "$registered" | grep -Eq '\+CEREG: [0-9]+,[15]([^0-9]|$)'; then
 registered=$(ubus -t10 call zwrt_zte_mdm.api run_at_process '{"cmd":"AT+C5GREG?"}' || true)
 printf '%s\n' "$registered" | grep -Eq '\+C5GREG: [0-9]+,[15]([^0-9]|$)' || { echo 'The modem is not registered on LTE or 5G SA; no scan started' >&2; exit 1; }
fi
attached=$(ubus -t10 call zwrt_zte_mdm.api run_at_process '{"cmd":"AT+CGATT?"}') || { echo 'Cannot read packet attachment; no scan started' >&2; exit 1; }
printf '%s\n' "$attached" | grep -q '+CGATT: 1' || { echo 'The modem is not attached to packet data; no scan started' >&2; exit 1; }
i=0
until ping -c1 -W2 1.1.1.1 >/dev/null 2>&1; do
 i=$((i+1)); test "$i" -lt 3 || { echo 'The modem cannot reach the connectivity-check address 1.1.1.1; no scan started' >&2; exit 1; }
 sleep 1
done
cat /proc/sys/kernel/random/boot_id
`
}

func (d *driver) runScanPhase(cfg Config, mask uint32, seconds int, stop <-chan struct{}, dir string) (cells []core.NetworkScanCell, natural bool, recovery string, why string, err error) {
	recovery = "unverified"
	phaseStart := time.Now()
	if err = os.MkdirAll(dir, 0700); err != nil {
		return
	}
	// Registration, attachment and actual data reachability are independent of
	// a scan callback. Do not arm a test whose starting connection is unhealthy.
	boot, e := sshExec(cfg, scanBaselineCommand(), nil, 40*time.Second, true)
	if e != nil {
		recovery, why = "not_started", "preflight"
		err = e
		return
	}
	// Before staging, preserve any already-recovered previous directory locally.
	old, e := sshExec(cfg, `D=`+scanRemoteDir+`; if test -r "$D/exclude"; then tar -czf - -X "$D/exclude" -C /tmp mc7510-cellscan-controlled; fi`, nil, 25*time.Second, true)
	if e != nil {
		err = e
		return
	}
	if len(old) > 0 {
		if err = os.WriteFile(filepath.Join(dir, "previous-device-evidence.tgz"), old, 0600); err != nil {
			return
		}
	}
	if err = stageScan(cfg, mask, seconds); err != nil {
		return
	}
	ctx, cancel := context.WithTimeout(context.Background(), time.Duration(seconds+180)*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, "ssh", sshArgs(cfg, scanRemoteDir+"/stream.sh", 8)...)
	hideConsole(cmd)
	input, e := cmd.StdinPipe()
	if e != nil {
		err = e
		return
	}
	output, e := cmd.StdoutPipe()
	if e != nil {
		err = e
		return
	}
	var stderr bytes.Buffer
	cmd.Stderr = &stderr
	if err = cmd.Start(); err != nil {
		return
	}
	finished := make(chan struct{})
	go func() {
		select {
		case <-stop:
			_, _ = input.Write([]byte("stop\n"))
		case <-finished:
		}
		_ = input.Close()
	}()
	scanner := bufio.NewScanner(output)
	scanner.Buffer(make([]byte, 16384), 100000)
	var status mcScanStatus
	var resultStatus uint32
	gotResult, environment, restored, bootMatch := false, false, false, false
	for scanner.Scan() {
		line := scanner.Text()
		switch {
		case line == "ENVIRONMENT_MATCH":
			environment = true
		case strings.HasPrefix(line, "BOOT "):
			bootMatch = strings.TrimSpace(line[5:]) == strings.TrimSpace(string(boot))
		case strings.HasPrefix(line, "STATUS "):
			if e = json.Unmarshal([]byte(line[7:]), &status); e != nil {
				err = e
				continue
			}
			d.scanMu.Lock()
			if status.Phase >= 2 {
				d.scanState.Message = "Checking network recovery…"
				d.scanState.Phase = "recovering"
			}
			d.scanMu.Unlock()
		case strings.HasPrefix(line, "RESULT "):
			raw, de := base64.StdEncoding.DecodeString(line[7:])
			if de != nil {
				err = de
				continue
			}
			if de = os.WriteFile(filepath.Join(dir, "scan-tlvs.bin"), raw, 0600); de != nil {
				err = de
				continue
			}
			cells, resultStatus, de = decodeNetworkScan(raw)
			if de != nil {
				err = de
				continue
			}
			gotResult = true
			natural = resultStatus == 0 && status.CancelSeen == 0
		case line == "RECOVERY recovered":
			recovery = "verified"
		case line == "stock_restored":
			restored = true
		case line == "STOPPED_BEFORE_ARM":
			recovery = "not_started"
		}
	}
	if e = scanner.Err(); e != nil && err == nil {
		err = e
	}
	e = cmd.Wait()
	close(finished)
	transportErr := e
	if !restored || recovery != "verified" || transportErr != nil {
		d.scanMu.Lock()
		d.scanState.Phase = "recovering"
		d.scanState.Message = "Reconnecting and checking recovery…"
		d.scanMu.Unlock()
		until := phaseStart.Add(time.Duration(seconds+130) * time.Second)
		for time.Now().Before(until) {
			ok, re := reconcileScan(cfg, strings.TrimSpace(string(boot)))
			if re == nil && ok {
				recovery = "verified"
				restored = true
				bootMatch = true
				break
			}
			if re != nil && strings.Contains(re.Error(), "BOOT_CHANGED") {
				break
			}
			time.Sleep(3 * time.Second)
		}
	}
	if ce := collectScan(cfg, dir); ce != nil && err == nil {
		err = fmt.Errorf("could not retrieve scan evidence: %w", ce)
	}
	var proof scanWireProof
	if err == nil {
		blob, re := os.ReadFile(filepath.Join(dir, "device-evidence.tgz"))
		if re == nil {
			proof, re = auditScanWire(blob, mask)
		}
		if re == nil {
			var raw []byte
			raw, re = scanArchiveEntry(blob, "scan-tlvs.bin")
			if re == nil {
				cells, resultStatus, re = decodeNetworkScan(raw)
				gotResult = re == nil
				_ = os.WriteFile(filepath.Join(dir, "scan-tlvs.bin"), raw, 0600)
			}
			if b, se := scanArchiveEntry(blob, "status.json"); se == nil {
				if se = json.Unmarshal(b, &status); se != nil {
					re = se
				}
			}
			if _, se := scanArchiveEntry(blob, "environment-match"); se == nil {
				environment = true
			}
		}
		if re != nil {
			err = re
		} else {
			natural = proof.Natural
			if proof.Result != resultStatus {
				err = errors.New("native and callback results disagree")
			}
		}
	}
	if scanStopped(stop) {
		why = "stopped"
	} else if proof.BeforeCancel && proof.Result != 0 {
		why = "modem"
	} else if !natural {
		why = "timeout"
	}
	if transportErr != nil && recovery != "verified" && err == nil {
		err = fmt.Errorf("network scan transport: %s; recovery remains unverified", sshFailureDetail(stderr.String(), transportErr))
	}
	if transportErr != nil && err == nil {
		d.scanMu.Lock()
		d.scanState.Warnings = append(d.scanState.Warnings, "The management connection was interrupted; scan evidence and network recovery were verified after reconnecting.")
		d.scanMu.Unlock()
	}
	audit := map[string]any{"native_proof": proof, "transport_interrupted": transportErr != nil, "mask": mask, "seconds": seconds, "status": status, "result": resultStatus, "confirmation_received": gotResult, "natural_completion": natural, "environment_match": environment, "boot_match": bootMatch, "recovery": recovery, "stock_restored": restored}
	b, _ := json.MarshalIndent(audit, "", "  ")
	_ = os.WriteFile(filepath.Join(dir, "verification.json"), b, 0600)
	if recovery == "not_started" && scanStopped(stop) {
		return cells, false, recovery, why, err
	}
	if err == nil && (!gotResult || !environment || !bootMatch || !restored || recovery != "verified" || status.Dropped != 0 || status.Mask != mask || status.Window != seconds) {
		err = errors.New("scan data or recovery verification incomplete; inspect saved evidence")
	}
	return
}

// Reconcile only an already-recovered device. Never starts another scan or
// sends a new RF request to compensate for a lost management connection.
func reconcileScan(cfg Config, boot string) (bool, error) {
	command := `set -e
 D=` + scanRemoteDir + `
 test "$(cat /proc/sys/kernel/random/boot_id)" = ` + shellQuote(boot) + ` || { echo BOOT_CHANGED >&2; exit 1; }
 test "$(cat "$D/recovery" 2>/dev/null)" = recovered
 "$D/restore.sh"
 for task in guardian emergency; do
  p=$(cat "$D/$task.pid")
  if test -r /proc/$p/cmdline && test "$(tr '\000' '\n' < /proc/$p/cmdline | sed -n '2p')" = "$D/$task.sh"; then kill "$p" 2>/dev/null || true; fi
 done
 rm -f /tmp/libcellscan_controlled.so
 rmdir /tmp/mc7510-cellscan-deploy.lock 2>/dev/null || true
 ` + scanBaselineCommand() + `
 echo RECOVERY_VERIFIED`
	b, e := sshExec(cfg, command, nil, 30*time.Second, true)
	return e == nil && strings.Contains(string(b), "RECOVERY_VERIFIED"), e
}

// Reserve equal shares of the remaining deadline for the remaining RATs.
// An early LTE completion leaves the saved time available to NR.
func scanPhaseBudget(remaining time.Duration, phases int) int {
	if phases < 1 || remaining <= 0 {
		return 0
	}
	return int(remaining.Seconds()) / phases
}
