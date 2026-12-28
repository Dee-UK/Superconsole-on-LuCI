package y5

import (
	"bufio"
	"bytes"
	"context"
	"crypto/rand"
	_ "embed"
	"encoding/binary"
	"encoding/hex"
	"errors"
	"fmt"
	"modemctl/core"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"time"
)

//go:embed network-scan.aarch64
var networkScanHelper []byte

// Callback ABI is checked against this inspected SDK, not assumed for other firmware.
const networkScanSDKHash = "273c33c7d869f401be48b5cf386588f7ffa1586cfe2cd8fae7281f30fed89ef9"

// sdkLibraries are the accepted Quectel SDK library identities (device/radio/radio-profile.h).
// The staged helpers' caller ABI is proven for each: on the E5 RG500L build, ql_nw_init,
// ql_nw_cell_band_scan (4552-byte callback) and ql_nw_set_cell_arfcn_list_lock (request 0x529,
// 644 bytes, same field offsets) match the Y5 RG600L build; only code generation and the
// library's own internal offsets differ. The first present library with a matching hash is used.
var sdkLibraries = [][2]string{
	{"/usr/lib/libqlril.so", networkScanSDKHash}, // Y5-210 RG600L (stock userspace)
	{"/usr/lib/e5-radio/e5-modem-compat/lib/libqlril.so", "c751236fcf010ec8d0b8d0bc7b7af55a8995e8bf8643904c8eaecae2ce1e74b4"}, // E5-250MA RG500L (e5-radio)
}

// stageSDKHelper verifies an accepted SDK library on the modem, stages helper as dir/name in a
// new private directory, and returns the verified library path for the helper's --library.
func stageSDKHelper(cfg Config, dir, name string, helper []byte, what string) (string, error) {
	return stageLibraryHelper(cfg, dir, name, helper, what, sdkLibraries)
}

func stageLibraryHelper(cfg Config, dir, name string, helper []byte, what string, libraries [][2]string) (string, error) {
	var candidates []string
	for _, l := range libraries {
		candidates = append(candidates, shellQuote(l[0]+"="+l[1]))
	}
	stage := `set -e; lib=; for c in ` + strings.Join(candidates, " ") + `; do p=${c%%=*}; h=${c#*=}; ` +
		`if [ -f "$p" ] && [ "$(sha256sum "$p" | cut -d ' ' -f 1)" = "$h" ]; then lib=$p; break; fi; done; ` +
		`[ -n "$lib" ] || { echo 'This modem has no verified library for ` + what + `' >&2; exit 1; }; ` +
		`umask 077; mkdir ` + dir + `; cat > ` + dir + `/` + name + `; chmod 700 ` + dir + `/` + name + `; printf '%s\n' "$lib"`
	out, err := sshExec(cfg, stage, helper, 20*time.Second, true)
	if err != nil {
		return "", err
	}
	lib := strings.TrimSpace(string(out))
	for _, l := range libraries {
		if l[0] == lib {
			return lib, nil
		}
	}
	return "", fmt.Errorf("unexpected library %q", lib)
}

type networkScanCell = core.NetworkScanCell
type networkScanState = core.NetworkScanState

// Decode the 4552-byte SDK callback; layout verified against sample_nw's
// callback at 0x403a24. Counts max 32 per RAT; cell records are 32 bytes;
// operator records are 39 bytes (7-byte PLMN, 32-byte name).
// MIPC cellmeasurement_info specifies quarter-dB units for all three signal
// fields; ql_ril_service copies them unchanged (see docs/Y5-NETWORK-SCAN.md).
func decodeNetworkScan(b []byte) ([]networkScanCell, uint32, error) {
	if len(b) != 4552 {
		return nil, 0, errors.New("unexpected network scan result size")
	}
	status := binary.LittleEndian.Uint32(b)
	if status > 2 || b[4] > 32 || b[5] > 32 {
		return nil, status, errors.New("invalid network scan response")
	}
	cells := []networkScanCell{}
	for r, rat := range []string{"LTE", "NR"} {
		for i := 0; i < int(b[4+r]); i++ {
			p := b[8+r*1024+i*32:][:32]
			op := b[2056+r*1248+i*39:][:39]
			text := func(v []byte) string {
				if n := bytes.IndexByte(v, 0); n >= 0 {
					v = v[:n]
				}
				return strings.ToValidUTF8(string(v), "�")
			}
			cell := networkScanCell{RAT: rat, Band: binary.LittleEndian.Uint16(p[2:]), ARFCN: binary.LittleEndian.Uint32(p[4:]), PCI: binary.LittleEndian.Uint32(p[8:]), RSRP: core.ScanSignal(int32(binary.LittleEndian.Uint32(p[12:]))), RSRQ: core.ScanSignal(int32(binary.LittleEndian.Uint32(p[16:]))), SNR: core.ScanSignal(int32(binary.LittleEndian.Uint32(p[20:]))), CellID: fmt.Sprintf("%X", binary.LittleEndian.Uint64(p[24:])), PLMN: text(op[:7])}
			rp, rq, sn := int32(binary.LittleEndian.Uint32(p[12:])), int32(binary.LittleEndian.Uint32(p[16:])), int32(binary.LittleEndian.Uint32(p[20:]))
			cell.RSRPRaw, cell.RSRQRaw, cell.SNRRaw = &rp, &rq, &sn
			cell.Operator = text(op[7:])
			cell.SetIdentity(binary.LittleEndian.Uint64(p[24:]))
			cells = append(cells, cell)
		}
	}
	sort.SliceStable(cells, func(i, j int) bool {
		if cells[i].RAT != cells[j].RAT {
			return cells[i].RAT == "LTE"
		}
		return cells[i].RSRP > cells[j].RSRP
	})
	return cells, status, nil
}

func (d *driver) apiNetworkScan(r *http.Request) (any, error) {
	d.scanMu.Lock()
	defer d.scanMu.Unlock()
	// On first load with no scan this session, show the last saved results so
	// the page is never blank after a restart.
	if !d.scanPreloaded && !d.scanState.Running && d.scanState.Started == "" && len(d.scanState.Cells) == 0 {
		d.scanPreloaded = true
		if st, ok := lastSavedScanState(); ok {
			d.scanState = st
		}
	}
	s := d.scanState
	if s.Running {
		s.Elapsed = core.ScanElapsed(s.Started)
	}
	s.Counts = core.CountScanCells(s.Cells)
	return s, nil
}

// lastSavedScanState combines the freshest saved LTE cells with the freshest
// saved NR cells (each may come from a different scan — e.g. a combined scan
// for LTE and an earlier NR-only scan), so a restart shows the last known map.
func lastSavedScanState() (networkScanState, bool) {
	root := filepath.Join(dataDir(), "scans")
	entries, err := os.ReadDir(root)
	if err != nil {
		return networkScanState{}, false
	}
	names := []string{}
	for _, e := range entries {
		if e.IsDir() {
			names = append(names, e.Name())
		}
	}
	// Directory names are sortable UTC timestamps; newest first.
	sort.Sort(sort.Reverse(sort.StringSlice(names)))
	var lte, nr []networkScanCell
	var lteWhen, nrWhen, evidence string
	for _, name := range names {
		if lte != nil && nr != nil {
			break
		}
		st, e := core.ReadNetworkScan(filepath.Join(root, name))
		if e != nil {
			continue
		}
		var l, n []networkScanCell
		for _, c := range st.Cells {
			if c.RAT == "NR" {
				n = append(n, c)
			} else {
				l = append(l, c)
			}
		}
		if lte == nil && len(l) > 0 {
			lte, lteWhen = l, st.Started
			if evidence == "" {
				evidence = st.EvidencePath
			}
		}
		if nr == nil && len(n) > 0 {
			nr, nrWhen = n, st.Started
			if evidence == "" {
				evidence = st.EvidencePath
			}
		}
	}
	if lte == nil && nr == nil {
		return networkScanState{}, false
	}
	cells := append(append([]networkScanCell{}, lte...), nr...)
	when := func(ts string) string {
		if t, e := time.Parse(time.RFC3339, ts); e == nil {
			return t.Local().Format("2 Jan 15:04")
		}
		return ts
	}
	msg := "Last saved results"
	switch {
	case lte != nil && nr != nil && lteWhen == nrWhen:
		msg += " from " + when(lteWhen)
	case lte != nil && nr != nil:
		msg += " — LTE " + when(lteWhen) + ", NR " + when(nrWhen)
	case lte != nil:
		msg += " — LTE " + when(lteWhen) + " (no saved NR cells)"
	default:
		msg += " — NR " + when(nrWhen) + " (no saved LTE cells)"
	}
	return networkScanState{
		Cells:        cells,
		Counts:       core.CountScanCells(cells),
		Message:      msg + ". Press Scan to refresh.",
		SavedTimes:   map[string]string{"LTE": lteWhen, "NR": nrWhen},
		Phase:        "finished",
		EvidencePath: evidence,
	}, true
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
		req.Backend = "sdk"
	}
	if req.Backend != "sdk" && req.Backend != "native" && req.Backend != "accumulate" {
		return nil, errors.New("choose the standard, native or accumulate scanner")
	}
	d.scanMu.Lock()
	defer d.scanMu.Unlock()
	if d.scanClosed {
		return nil, errors.New("modem connection closed")
	}
	if d.scanState.Running {
		return nil, errors.New("a network scan is already running")
	}
	release, err := acquireHostOperation(d.host, "network scan")
	if err != nil {
		return nil, err
	}
	stop := make(chan struct{})
	d.scanStop = stop
	d.scanState = networkScanState{Backend: req.Backend, Running: true, Message: "Preparing scan…", Cells: []networkScanCell{}, Started: time.Now().Format(time.RFC3339), Seconds: req.Seconds, Phase: "preparing", Recovery: "not_checked"}
	cfg := d.conf()
	go func() { defer release(); d.runNetworkScan(cfg, req.RAT, req.Seconds, stop, req.Backend) }()
	return d.scanState, nil
}
func (d *driver) stopNetworkScan() {
	d.scanMu.Lock()
	defer d.scanMu.Unlock()
	if d.scanState.Running && !d.scanState.Stopping {
		d.scanState.Stopping = true
		d.scanState.Message = "Stopping scan…"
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

// A phase owns one SDK request. A received callback and a clean helper exit
// are both required before another phase may start.
type y5ScanPhase struct {
	core.NetworkScanPhase
	Cells    []networkScanCell
	Started  bool
	Settled  bool
	Warnings []string
}

func scanRATName(rat int) string {
	if rat == 1 {
		return "NR"
	}
	return "LTE"
}
func scanStopped(stop <-chan struct{}) bool {
	select {
	case <-stop:
		return true
	default:
		return false
	}
}

// Keep a reserved budget for NR: a slow LTE sweep must not consume it all.
// The limit covers RF scanning; staging, cancellation and recovery add overhead.
func y5ScanSurvey(rat, seconds int, stop <-chan struct{}, run func(int, int) y5ScanPhase, publish func(y5ScanPhase)) []y5ScanPhase {
	rats := []int{rat}
	if rat == 0 {
		rats = []int{2, 1}
	}
	phases := []y5ScanPhase{}
	for _, r := range rats {
		if scanStopped(stop) {
			break
		}
		phase := run(r, seconds/len(rats))
		phases = append(phases, phase)
		publish(phase)
		if !phase.Settled || scanStopped(stop) {
			break
		}
	}
	return phases
}

func y5ScanOutcome(phases []y5ScanPhase, stopped bool, expected int) string {
	complete := len(phases) == expected && !stopped
	count := 0
	for _, p := range phases {
		count += len(p.Cells)
		complete = complete && p.Status != nil && *p.Status == 0 && p.Error == "" && p.FinishReason == ""
	}
	if complete {
		return "completed"
	}
	if count > 0 {
		return "partial"
	}
	if stopped {
		return "stopped"
	}
	for _, p := range phases {
		if p.Error != "" {
			return "failed"
		}
	}
	return "timed_out"
}

func (d *driver) runNetworkScan(cfg Config, rat, seconds int, stop <-chan struct{}, backend string) {
	evidenceDir := filepath.Join(dataDir(), "scans", time.Now().UTC().Format("20060102T150405Z")+"-"+core.RandomHex(4))
	save := func(snapshot networkScanState) {
		if err := core.SaveNetworkScan(evidenceDir, snapshot); err != nil {
			d.scanMu.Lock()
			if d.scanStop == stop {
				d.scanState.Warnings = append(d.scanState.Warnings, "Could not save scan evidence: "+err.Error())
			}
			d.scanMu.Unlock()
		}
	}
	if backend == "accumulate" {
		d.runNetworkScanAccumulate(cfg, rat, seconds, stop, evidenceDir, save)
		return
	}
	phases := y5ScanSurvey(rat, seconds, stop, func(r, limit int) y5ScanPhase {
		d.scanMu.Lock()
		if !d.scanState.Stopping {
			d.scanState.Phase = "preparing " + scanRATName(r)
			d.scanState.Message = "Preparing " + scanRATName(r) + " scan…"
		}
		d.scanMu.Unlock()
		return d.runNetworkScanPhaseBackend(cfg, r, limit, stop, filepath.Join(evidenceDir, scanRATName(r)), backend)
	}, func(p y5ScanPhase) {
		d.scanMu.Lock()
		// Allocate new slices so snapshots being saved/read cannot be mutated.
		d.scanState.Cells = append(append([]networkScanCell{}, d.scanState.Cells...), p.Cells...)
		d.scanState.Phases = append(append([]core.NetworkScanPhase{}, d.scanState.Phases...), p.NetworkScanPhase)
		d.scanState.Counts = core.CountScanCells(d.scanState.Cells)
		d.scanState.EvidencePath = evidenceDir
		d.scanState.Warnings = append(d.scanState.Warnings, p.Warnings...)
		if p.Error != "" {
			d.scanState.Warnings = append(d.scanState.Warnings, p.RAT+": "+p.Error)
		}
		if p.Status != nil && *p.Status == 1 && backend == "sdk" {
			d.scanState.Warnings = append(d.scanState.Warnings, p.RAT+" returned partial results; coverage is not complete.")
		}
		snapshot := d.scanState
		d.scanMu.Unlock()
		save(snapshot) // Preserve LTE on disk and in the UI before starting NR.
	})
	started := false
	for _, p := range phases {
		started = started || p.Started
	}
	recovery := "not_started"
	if started {
		d.scanMu.Lock()
		d.scanState.Phase = "recovering"
		d.scanState.Message = "Checking network recovery…"
		d.scanMu.Unlock()
		recovery = verifyNetworkScanRecovery(cfg)
	}
	expected := 1
	if rat == 0 {
		expected = 2
	}
	d.scanMu.Lock()
	s := &d.scanState
	s.Recovery = recovery
	s.Outcome = y5ScanOutcome(phases, scanStopped(stop), expected)
	s.FinishReason = ""
	for _, p := range phases {
		if p.FinishReason != "" {
			s.FinishReason = p.FinishReason
		}
	}
	if scanStopped(stop) {
		s.FinishReason = "stopped"
	}
	s.Message = map[string]string{"completed": "Scan complete", "partial": "Partial survey — collected cells retained", "failed": "Scan failed", "stopped": "Scan stopped", "timed_out": "Scan ended — no cells reported"}[s.Outcome]
	if !started {
		s.Message = "Scan not started"
	}
	if s.Outcome == "failed" {
		for _, p := range phases {
			if p.Error != "" {
				s.Error = p.RAT + ": " + p.Error
				break
			}
		}
	}
	s.Phase = "finished"
	s.Finished = time.Now().Format(time.RFC3339)
	s.Elapsed = core.ScanElapsed(s.Started)
	s.Running, s.Stopping = false, false
	snapshot := *s
	d.scanMu.Unlock()
	save(snapshot)
}

// Completion is bimodal: a scan either engages and finishes fast (observed
// 30-60s, rarely to ~2.5min) or never engages and burns the whole deadline.
// So a short attempt plus retry beats one long wait — fast results land at
// once, stuck scans are abandoned quickly, and intermittent NR is captured
// whenever it fires and then retained in the union.
const (
	accumulateAttemptSeconds = 40 // the helper exits early on natural completion; this caps stuck attempts so they retry sooner
	accumulateMinRemaining   = 25 // do not begin an attempt with less time than this
)

// runNetworkScanAccumulate repeats short native scans within the budget and
// unions unique (cell, PLMN) measurements across every attempt.
func (d *driver) runNetworkScanAccumulate(cfg Config, rat, seconds int, stop <-chan struct{}, evidenceDir string, save func(networkScanState)) {
	d.runNetworkScanAccumulateWith(rat, seconds, stop, evidenceDir, save,
		func(r, limit int, dir string) y5ScanPhase {
			return d.runNetworkScanPhaseBackend(cfg, r, limit, stop, dir, "native")
		}, func() string { return verifyNetworkScanRecovery(cfg) })
}

func (d *driver) runNetworkScanAccumulateWith(rat, seconds int, stop <-chan struct{}, evidenceDir string, save func(networkScanState), run func(int, int, string) y5ScanPhase, recoverConnection func() string) {
	rats := []int{rat}
	if rat == 0 {
		rats = []int{2, 1}
	}
	deadline := time.Now().Add(time.Duration(seconds) * time.Second)
	accum := []networkScanCell{}
	index := map[string]int{}
	seenWarn := map[string]bool{}
	merge := func(cells []networkScanCell) {
		for _, c := range cells {
			key := fmt.Sprintf("%s/%d/%d/%d/%s/%s", c.RAT, c.Band, c.ARFCN, c.PCI, c.CellID, c.PLMN)
			if i, ok := index[key]; ok {
				// Keep the strongest reading; NaN sentinels never win (NaN != NaN).
				if c.RSRP > accum[i].RSRP || accum[i].RSRP != accum[i].RSRP {
					accum[i] = c
				}
				continue
			}
			index[key] = len(accum)
			accum = append(accum, c)
		}
	}
	attempts, completions, started := 0, 0, false
	var scanError string
	for i := 0; !scanStopped(stop) && time.Until(deadline) >= accumulateMinRemaining*time.Second; i++ {
		r := rats[i%len(rats)]
		attemptSecs := accumulateAttemptSeconds
		if rem := int(time.Until(deadline).Seconds()); rem < attemptSecs {
			attemptSecs = rem
		}
		attempts++
		counts := core.CountScanCells(accum)
		d.scanMu.Lock()
		if !d.scanState.Stopping {
			d.scanState.Phase = "survey " + scanRATName(r)
			d.scanState.Message = fmt.Sprintf("Survey — attempt %d (%s); %d LTE + %d NR cells so far", attempts, scanRATName(r), counts.LTE, counts.NR)
		}
		d.scanMu.Unlock()
		phase := run(r, attemptSecs, filepath.Join(evidenceDir, fmt.Sprintf("attempt-%02d-%s", attempts, scanRATName(r))))
		started = started || phase.Started
		if phase.Settled && phase.Error == "" && phase.Status != nil && *phase.Status == 0 && phase.FinishReason == "" {
			completions++
		}
		merge(phase.Cells)
		d.scanMu.Lock()
		// New slices so an in-flight snapshot save cannot be mutated.
		d.scanState.Cells = append([]networkScanCell{}, accum...)
		d.scanState.Counts = core.CountScanCells(accum)
		d.scanState.EvidencePath = evidenceDir
		for _, w := range phase.Warnings {
			// Confirmed partial results are normal. Uncertain termination is not:
			// retain its warning and prohibit another modem request below.
			if phase.Settled && strings.Contains(w, "partial (result 1)") {
				continue
			}
			if !seenWarn[w] {
				seenWarn[w] = true
				d.scanState.Warnings = append(d.scanState.Warnings, w)
			}
		}
		d.scanState.Phases = append(append([]core.NetworkScanPhase{}, d.scanState.Phases...), phase.NetworkScanPhase)
		if !phase.Settled || phase.Error != "" {
			scanError = phase.Error
			if scanError == "" {
				scanError = "Scan termination was not confirmed; no further attempt started"
			}
			d.scanState.Error = scanError
		}
		snapshot := d.scanState
		d.scanMu.Unlock()
		save(snapshot)
		if scanError != "" {
			break
		}
	}
	recovery := "not_started"
	if started {
		d.scanMu.Lock()
		d.scanState.Phase = "recovering"
		d.scanState.Message = "Checking network recovery…"
		d.scanMu.Unlock()
		recovery = recoverConnection()
	}
	d.scanMu.Lock()
	s := &d.scanState
	s.Recovery = recovery
	counts := core.CountScanCells(s.Cells)
	s.Counts = counts
	stopped := scanStopped(stop)
	switch {
	case scanError != "":
		s.Outcome, s.Message = "failed", "Survey halted — scan failed or termination was not confirmed"
		if counts.LTE+counts.NR > 0 {
			s.Outcome = "partial"
			s.Message += "; collected cells retained"
		}
	case !started:
		s.Outcome, s.Message = "timed_out", "Scan not started"
	case stopped:
		s.Outcome = "stopped"
		s.Message = fmt.Sprintf("Survey stopped — %d LTE + %d NR cells from %d attempts", counts.LTE, counts.NR, attempts)
	case counts.LTE+counts.NR == 0:
		s.Outcome = "timed_out"
		s.Message = fmt.Sprintf("Survey ended — no cells from %d attempts", attempts)
	default:
		s.Outcome = "partial"
		// The budget can expire before every requested radio has been sampled.
		// Registration recovery is recorded separately from survey completion.
		if attempts >= len(rats) && completions == attempts {
			s.Outcome = "completed"
		}
		s.Message = fmt.Sprintf("Survey — %d LTE + %d NR unique cells from %d attempts (%d completed)", counts.LTE, counts.NR, attempts, completions)
	}
	if stopped {
		s.FinishReason = "stopped"
	}
	s.Phase = "finished"
	s.Finished = time.Now().Format(time.RFC3339)
	s.Elapsed = core.ScanElapsed(s.Started)
	s.Running, s.Stopping = false, false
	snapshot := *s
	d.scanMu.Unlock()
	save(snapshot)
}

func (d *driver) runNetworkScanPhase(cfg Config, rat, seconds int, stop <-chan struct{}, evidenceDir string) y5ScanPhase {
	return d.runNetworkScanPhaseBackend(cfg, rat, seconds, stop, evidenceDir, "sdk")
}

func (d *driver) runNetworkScanPhaseBackend(cfg Config, rat, seconds int, stop <-chan struct{}, evidenceDir, backend string) (phase y5ScanPhase) {
	phase.RAT = scanRATName(rat)
	phase.Seconds = seconds
	var cells []networkScanCell
	var resultErr error
	finishReason := ""
	gotResult := false
	var modemStatus uint32
	cancelConfirmed := false
	start := time.Now()
	defer func() {
		phase.Cells = cells
		phase.Elapsed = int(time.Since(start).Seconds())
		phase.FinishReason = finishReason
		if gotResult {
			phase.Status = &modemStatus
		}
		if phase.Started && !gotResult {
			phase.Warnings = append(phase.Warnings, "Scan termination was not confirmed; no further phase will start. Connection checks do not prove the radio scan has stopped.")
		}
		if backend == "native" && phase.Started && finishReason != "" && !cancelConfirmed {
			resultErr = errors.Join(resultErr, errors.New("native cancellation was not confirmed"))
		}
		if backend == "native" && gotResult && modemStatus != 0 {
			// Observed Y5 cancellation: original result 1 plus a distinct
			// successful abort acknowledgement returns measured cells. Only
			// this paired, host-requested cancellation is considered partial.
			if modemStatus == 1 && finishReason != "" && cancelConfirmed {
				phase.Warnings = append(phase.Warnings, "Native scan ended at the requested stop; returned measurements are partial (result 1).")
			} else {
				resultErr = errors.Join(resultErr, fmt.Errorf("native modem scan returned result %d", modemStatus))
			}
		}
		phase.Settled = gotResult && resultErr == nil
		// Status 2 is a terminal modem result, but don't start another phase
		// after a failed scan: its radio recovery is not assured.
		if resultErr != nil {
			phase.Error = resultErr.Error()
		}
		phase.Outcome = core.ScanOutcome(finishReason, modemStatus, gotResult, len(cells))
		if resultErr != nil {
			phase.Outcome = "failed"
		}
	}()
	// Stage only in a unique private tmpfs directory, with cleanup after every exit.
	var token [12]byte
	if _, resultErr = rand.Read(token[:]); resultErr != nil {
		return
	}
	dir := "/tmp/modemctl-scan-" + hex.EncodeToString(token[:])
	rawName, libraryArg := "sdk-response.bin", ""
	prefix := ""
	if backend == "native" {
		rawName = "native-response.bin"
		var library string
		if library, resultErr = stageLibraryHelper(cfg, dir, "scan", networkScanNativeHelper, "native scans", nativeScanLibraries); resultErr != nil {
			return
		}
		// The same helper uses dlopen by soname. Expose only the selected
		// library to that process, without switching libc or the system loader.
		prefix = "ln -s " + shellQuote(library) + " " + dir + "/libmipc_msg.so && LD_LIBRARY_PATH=" + dir + " "
	} else {
		var library string
		if library, resultErr = stageSDKHelper(cfg, dir, "scan", networkScanHelper, "network scans"); resultErr != nil {
			return
		}
		libraryArg = "--library " + shellQuote(library) + " "
	}
	defer func() {
		_, _ = sshExec(cfg, "rm -f "+dir+"/scan "+dir+"/libmipc_msg.so; rmdir "+dir, nil, 10*time.Second, true)
	}()
	select {
	case <-stop:
		finishReason = "stopped"
		return
	default:
	}
	ctx, cancel := context.WithTimeout(context.Background(), time.Duration(seconds+30)*time.Second)
	defer cancel()
	cmd := tp.shell(ctx, cfg, prefix+dir+"/scan "+libraryArg+strconv.Itoa(rat)+" "+strconv.Itoa(seconds))
	cmd.WaitDelay = 3 * time.Second
	input, err := cmd.StdinPipe()
	if err != nil {
		resultErr = err
		return
	}
	output, err := cmd.StdoutPipe()
	if err != nil {
		resultErr = err
		return
	}
	var stderr bytes.Buffer
	cmd.Stderr = &stderr
	if resultErr = cmd.Start(); resultErr != nil {
		return
	}
	// Once SSH is launched, loss of STARTED output cannot prove no RF scan ran.
	phase.Started = true
	startup := time.AfterFunc(20*time.Second, cancel)
	defer startup.Stop()
	finished := make(chan struct{})
	go func() {
		select {
		case <-stop:
			_, _ = input.Write([]byte("stop\n"))
			_ = input.Close()
			// Bound the host wait even if the SDK's abort call wedges. This
			// does NOT establish that the modem stopped scanning.
			timer := time.NewTimer(20 * time.Second)
			defer timer.Stop()
			select {
			case <-finished:
			case <-timer.C:
				cancel()
			}
		case <-finished:
		}
		_ = input.Close()
	}()
	scanner := bufio.NewScanner(output)
	scanner.Buffer(make([]byte, 16384), 140000)

	for scanner.Scan() {
		line := scanner.Text()
		if line == "STARTED" {
			startup.Stop()
			phase.Started = true
			d.scanMu.Lock()
			if !d.scanState.Stopping {
				d.scanState.Message = "Scanning " + scanRATName(rat) + " cells…"
				d.scanState.Phase = "scanning " + scanRATName(rat)
			}
			d.scanMu.Unlock()
		}
		if line == "FINISH timeout" {
			finishReason = "timeout"
		}
		if line == "FINISH stopped" {
			finishReason = "stopped"
		}
		if backend == "native" && strings.HasPrefix(line, "CANCEL ") {
			raw, e := hex.DecodeString(strings.TrimPrefix(line, "CANCEL "))
			if e == nil {
				code, parseErr := core.NativeNetworkScanStatus(raw)
				cancelConfirmed = parseErr == nil && code == 0
				if parseErr != nil {
					resultErr = errors.Join(resultErr, parseErr)
				}
				if e = os.MkdirAll(evidenceDir, 0700); e == nil {
					e = os.WriteFile(filepath.Join(evidenceDir, "native-cancel.bin"), raw, 0600)
				}
				if e != nil {
					phase.Warnings = append(phase.Warnings, "Could not save cancellation response: "+e.Error())
				}
			} else {
				resultErr = errors.Join(resultErr, e)
			}
		}
		if strings.HasPrefix(line, "SCAN ") {
			raw, e := hex.DecodeString(strings.TrimPrefix(line, "SCAN "))
			if e != nil {
				resultErr = e
				continue
			}
			var status uint32
			if backend == "native" {
				cells, status, resultErr = decodeNativeNetworkScan(raw)
			} else {
				cells, status, resultErr = decodeNetworkScan(raw)
			}
			modemStatus = status
			if backend == "sdk" && len(raw) == 4552 && (raw[4] == 32 || raw[5] == 32) {
				phase.Warnings = append(phase.Warnings, "The Y5 SDK reached its 32-entry limit; additional cells may be omitted.")
			}
			gotResult = resultErr == nil
			if gotResult {
				if e = os.MkdirAll(evidenceDir, 0700); e == nil {
					e = os.WriteFile(filepath.Join(evidenceDir, rawName), raw, 0600)
				}
				if e != nil {
					phase.Warnings = append(phase.Warnings, "Could not save raw response: "+e.Error())
				}
			}
			if backend == "sdk" && status == 2 {
				resultErr = errors.Join(resultErr, errors.New("modem reported that the scan failed"))
			}
		}
	}
	readErr := scanner.Err()
	waitErr := cmd.Wait()
	close(finished)
	if resultErr == nil && readErr != nil {
		resultErr = readErr
	}
	if resultErr == nil && waitErr != nil {
		resultErr = fmt.Errorf("network scan: %s (%v)", strings.TrimSpace(stderr.String()), waitErr)
	}
	if resultErr == nil && !gotResult {
		resultErr = errors.New("modem returned no scan result")
	}
	return
}

func networkScanMessage(message, reason string, count, seconds int) string {
	return core.NetworkScanMessage(message, reason, count, seconds)
}

// Read-only postconditions; these do not restart or reconfigure the Y5.
func verifyNetworkScanRecovery(cfg Config) string {
	r, e := sshAT(cfg, "AT+CEREG?")
	registered := e == nil && core.ScanRegistered(r)
	if !registered {
		r, e = sshAT(cfg, "AT+C5GREG?")
		registered = e == nil && core.ScanRegistered(r)
	}
	if !registered {
		return "unverified"
	}
	r, e = sshAT(cfg, "AT+CGATT?")
	if e != nil || !strings.Contains(r, "+CGATT: 1") {
		return "unverified"
	}
	_, e = sshExec(cfg, "ping -c 1 -W 2 1.1.1.1", nil, 10*time.Second, true)
	if e != nil {
		return "unverified"
	}
	return "verified"
}
