package scan

import (
	"bufio"
	"context"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"time"

	"modemctl/contract"
	"modemctl/control"
)

const (
	maskLTE, maskNR = 4, 128
	phaseSeconds    = 10 // what the helper is proven at per RAT, within the budget
	minSeconds      = 10
	maxSeconds      = 600
	stateName       = "state.json"
	cancelName      = "cancel"
	channel         = "/dev/ttyCMIPC6"
	unconfirmed     = "/tmp/modemctl-native-scan-unconfirmed"
)

// Runner surveys one modem.
type Runner struct {
	// Survey is the platform adapter for the same helper protocol, when
	// direct execution is owned by the modem runtime.
	Survey func(mask, seconds int) (string, error)
	Helper string // the native helper
	Dir    string // durable: progress, the last result and the stop request
	Proc   string // /proc, for the checks before a scan; empty skips them in simulation
	Marker string // set by the helper when a scan's end is unconfirmed
}

// State is the Scan page's view.
type State struct {
	Running  bool     `json:"running"`
	Backend  string   `json:"backend,omitempty"`
	Phase    string   `json:"phase,omitempty"`
	Message  string   `json:"message,omitempty"`
	Outcome  string   `json:"outcome,omitempty"`
	Error    string   `json:"error,omitempty"`
	Started  int64    `json:"started,omitempty"`
	Finished int64    `json:"finished,omitempty"`
	Cells    []Cell   `json:"cells"`
	Warnings []string `json:"warnings,omitempty"`
}

// Read is the page's state.
func (r Runner) Read() State {
	s := State{Cells: []Cell{}}
	if raw, err := os.ReadFile(filepath.Join(r.Dir, stateName)); err == nil && json.Unmarshal(raw, &s) == nil && s.Cells == nil {
		s.Cells = []Cell{}
	}
	return s
}

func (r Runner) save(s State) {
	raw, err := json.Marshal(s)
	if err != nil {
		return
	}
	path := filepath.Join(r.Dir, stateName)
	if os.WriteFile(path+".new", raw, 0o600) == nil {
		os.Rename(path+".new", path)
	}
}

// Cancel asks a running scan to stop. The helper cancels on the modem and reports.
func (r Runner) Cancel() error {
	if err := os.MkdirAll(r.Dir, 0o700); err != nil {
		return err
	}
	return os.WriteFile(filepath.Join(r.Dir, cancelName), nil, 0o600)
}

// Check refuses a scan the modem is not ready for. The channel is free now, but
// another process holding it would interleave frames. An unconfirmed earlier scan must
// be looked at, not retried over. Firmware identity is informational: readiness
// depends on the running radio service and channel, not a binary allowlist.
func (r Runner) Check() error {
	refuse := func(message string) error { return control.Refusal{Code: "scan_unavailable", Message: message} }
	if r.Marker != "" {
		if _, err := os.Stat(r.Marker); err == nil {
			return refuse("An earlier scan's end was not confirmed, so another will not start.")
		}
	}
	if r.Proc == "" {
		return nil
	}
	if _, err := os.Stat(r.Helper); err != nil {
		return refuse("The scan helper is missing.")
	}
	found := false
	pids, err := os.ReadDir(r.Proc)
	if err != nil {
		return refuse("Running processes could not be read.")
	}
	for _, p := range pids {
		if _, err := strconv.Atoi(p.Name()); err != nil {
			continue
		}
		base := filepath.Join(r.Proc, p.Name())
		fds, _ := os.ReadDir(filepath.Join(base, "fd"))
		for _, fd := range fds {
			if target, _ := os.Readlink(filepath.Join(base, "fd", fd.Name())); target == channel {
				return refuse("Another process is using the modem's scan channel.")
			}
		}
		if comm, _ := os.ReadFile(filepath.Join(base, "comm")); strings.TrimSpace(string(comm)) == "zte_topsw_nwinf" {
			found = true
		}
	}
	if !found {
		return refuse("ZTE's radio daemon is not running.")
	}
	return nil
}

// Plan checks a request, and returns how long the guard should allow.
func Plan(data map[string]any) (time.Duration, error) {
	seconds, _ := data["seconds"].(float64)
	if seconds < minSeconds || seconds > maxSeconds || seconds != float64(int(seconds)) {
		return 0, control.Refusal{Code: "invalid_request", Message: fmt.Sprintf("A scan runs for %d to %d seconds.", minSeconds, maxSeconds)}
	}
	rat, _ := data["rat"].(float64)
	if rat != 0 && rat != 1 && rat != 2 {
		return 0, control.Refusal{Code: "invalid_request", Message: "Choose LTE, NR or both."}
	}
	return time.Duration(seconds+120) * time.Second, nil
}

func masks(rat float64) []int {
	switch rat {
	case 1:
		return []int{maskNR}
	case 2:
		return []int{maskLTE}
	}
	return []int{maskLTE, maskNR}
}

type phase struct {
	cells   []Cell
	status  uint32
	reason  string // timeout, stopped, connection_lost, modem
	settled bool
	err     error
}

// run is one helper invocation. Keeping stdin open is what keeps it going: if this
// process dies, the helper sees the pipe close and cancels on the modem by itself.
func (r Runner) run(mask, seconds int) (p phase) {
	if r.Survey != nil {
		output, err := r.Survey(mask, seconds)
		return readPhase(bufio.NewScanner(strings.NewReader(output)), func() error { return err })
	}
	ctx, cancel := context.WithTimeout(context.Background(), time.Duration(seconds+25)*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, r.Helper, strconv.Itoa(mask), strconv.Itoa(seconds), filepath.Join(r.Dir, cancelName))
	cmd.WaitDelay = 2 * time.Second
	in, err := cmd.StdinPipe()
	if err != nil {
		p.err = err
		return
	}
	defer in.Close()
	out, err := cmd.StdoutPipe()
	if err != nil {
		p.err = err
		return
	}
	if err = cmd.Start(); err != nil {
		p.err = err
		return
	}
	return readPhase(bufio.NewScanner(out), cmd.Wait)
}

func readPhase(lines *bufio.Scanner, wait func() error) (p phase) {
	var err error
	var scanRaw, cancelRaw []byte
	settled := ""

	lines.Buffer(make([]byte, 16384), 140000)
	for lines.Scan() {
		line := lines.Text()
		switch {
		case strings.HasPrefix(line, "FINISH "):
			p.reason = "timeout"
			if line == "FINISH stopped" {
				p.reason = "stopped"
			}
		case strings.HasPrefix(line, "SCAN "):
			scanRaw, err = hex.DecodeString(line[5:])
		case strings.HasPrefix(line, "CANCEL "):
			cancelRaw, err = hex.DecodeString(line[7:])
		case strings.HasPrefix(line, "SETTLED "):
			settled = line
		}
		if err != nil {
			p.err = errors.Join(p.err, err)
			err = nil
		}
	}
	waited := wait()
	if len(scanRaw) == 0 {
		p.err = errors.Join(p.err, errors.New("no scan response was received, so its end is not confirmed"))
		return
	}
	p.cells, p.status, err = Decode(scanRaw)
	p.err = errors.Join(p.err, err, lines.Err())
	if p.reason != "" || len(cancelRaw) != 0 {
		if code, e := Status(cancelRaw); e != nil || code != 0 || p.reason == "" {
			p.err = errors.Join(p.err, errors.New("the cancellation was not confirmed"))
		}
	}
	if p.err != nil || waited != nil || settled != fmt.Sprintf("SETTLED %d", p.status) || p.status > 1 {
		p.err = errors.Join(p.err, waited, fmt.Errorf("the scan did not complete (status %d)", p.status))
		return
	}
	if p.status == 1 && p.reason == "" {
		p.reason = "modem"
	}
	p.settled = true
	return
}

func merge(old, fresh []Cell) []Cell {
	index := map[string]int{}
	key := func(c Cell) string {
		return fmt.Sprintf("%s/%d/%d/%d/%s/%s", c.RAT, c.Band, c.ARFCN, c.PCI, c.CellID, c.PLMN)
	}
	for i, c := range old {
		index[key(c)] = i
	}
	for _, c := range fresh {
		i, seen := index[key(c)]
		switch {
		case !seen:
			index[key(c)] = len(old)
			old = append(old, c)
		case c.RSRP != nil && (old[i].RSRP == nil || *c.RSRP > *old[i].RSRP):
			old[i] = c
		}
	}
	return old
}

// Work is the job. An accumulator repeats short surveys and keeps the strongest
// reading of each cell. The standard survey runs each RAT once. Each phase is separate,
// so an interruption keeps the phases already finished.
func (r Runner) Work(t control.Task) contract.Outcome {
	seconds, _ := t.Data["seconds"].(float64)
	rat, _ := t.Data["rat"].(float64)
	backend, _ := t.Data["backend"].(string)
	accumulate := backend == "accumulate"
	if err := os.MkdirAll(r.Dir, 0o700); err != nil {
		return contract.Outcome{Result: contract.ResultFailed, Detail: "The scan's folder could not be created."}
	}
	os.Remove(filepath.Join(r.Dir, cancelName))
	deadline := time.Now().Add(time.Duration(seconds) * time.Second)
	state := State{Running: true, Backend: backend, Started: time.Now().Unix(), Cells: []Cell{}}
	list := masks(rat)
	reason, failure, partial := "", "", false
	for attempt, next := 0, 0; ; attempt++ {
		if _, err := os.Stat(filepath.Join(r.Dir, cancelName)); err == nil {
			reason = "stopped"
			break
		}
		left := int(time.Until(deadline).Seconds())
		// A ten-second request must still allow the first ten-second survey.
		if attempt == 0 {
			left = int(seconds)
		}
		if left < 1 || (r.Survey != nil && left < minSeconds) {
			reason = "timeout"
			break
		}
		if !accumulate && next >= len(list) {
			break
		}
		secs := min(phaseSeconds, left)
		if !accumulate {
			secs = min(phaseSeconds, left/(len(list)-next))
			if secs < 1 {
				reason = "timeout"
				break
			}
		}
		mask := list[next%len(list)]
		name := "LTE"
		if mask == maskNR {
			name = "NR"
		}
		state.Phase, state.Message = "scanning "+name, fmt.Sprintf("%s survey · attempt %d", name, attempt+1)
		r.save(state)
		t.Progress(state.Message)
		p := r.run(mask, secs)
		state.Cells = merge(state.Cells, p.cells)
		r.save(state)
		next++
		if p.err != nil || !p.settled {
			failure = "The scan did not finish cleanly, so no further scan was started."
			if p.err != nil {
				state.Warnings = append(state.Warnings, p.err.Error())
			}
			break
		}
		if p.status != 0 {
			partial = true
		}
		if p.reason == "stopped" {
			reason = "stopped"
			break
		}
	}
	// An accumulator is meant to use its whole budget, so reaching it is finishing.
	if accumulate && reason == "timeout" {
		reason = ""
	}
	outcome := "completed"
	switch {
	case failure != "" && len(state.Cells) > 0, reason != "" && len(state.Cells) > 0, partial:
		outcome = "partial"
	case failure != "":
		outcome = "failed"
	case reason == "stopped":
		outcome = "stopped"
	case reason != "":
		outcome = "timed_out"
	}
	state.Running, state.Phase, state.Outcome, state.Error, state.Finished = false, "finished", outcome, failure, time.Now().Unix()
	state.Message = fmt.Sprintf("%d cell records", len(state.Cells))
	if accumulate {
		state.Warnings = append(state.Warnings, "Signal readings are the strongest observed during this survey.")
	}
	r.save(state)
	os.Remove(filepath.Join(r.Dir, cancelName))
	out := contract.Outcome{Result: contract.ResultVerified, Detail: state.Message + " saved."}
	switch outcome {
	case "failed":
		out = contract.Outcome{Result: contract.ResultFailed, Detail: failure}
	case "partial", "stopped", "timed_out":
		out = contract.Outcome{Result: contract.ResultAcknowledged, Detail: "The scan ended early (" + outcome + "). " + state.Message + " saved."}
	}
	return out
}
