package t830

import (
	"context"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"time"

	"modemctl/contract"
	"modemctl/control"
	"modemctl/core"
	"modemctl/mipc/scan"
)

// Network Scan on the T830 is a cell survey through the common MediaTek MIPC survey
// helper (superconsole-mipc-scan, built from mipc/helpers/network-scan-native.c)
// behind the platform adapter's scan-cells operation, decoded by the shared
// core.DecodeNativeNetworkScan. product-scan-trial (nsmith1979's ER701, 9 Dec 2026): the T830
// answered the same request as the MC7510; LTE settled in about 10 s with 37 cells and
// NR in about 19 s with 7, with data up throughout. Where the helper is not installed the
// page falls back to the operator search (3GPP TS 27.007 +COPS=?), which lists networks
// but no cells.

const (
	scanName       = "scan"
	scanStateName  = "state.json"
	scanCancelName = "cancel"
	// The adapter allows the operator search 180 s; the job allows a little more.
	scanTimeout = 200 * time.Second
	// A survey of each radio is bounded by the page's time (10-180 s, default 60) plus
	// the helper's 8 s cancellation and a margin.
	surveyDefault = 60
	surveyMargin  = 25 * time.Second
)

// Network is one entry of the operator search.
type Network struct {
	PLMN     string `json:"plmn"`
	Operator string `json:"operator,omitempty"`
	RAT      string `json:"rat"`
	Status   string `json:"status"` // available, current, forbidden or unknown
}

// ScanState is the Network Scan page's view: cells from the survey, or networks from
// the operator-search fallback.
type ScanState struct {
	Warnings []string  `json:"warnings,omitempty"`
	Running  bool      `json:"running"`
	Backend  string    `json:"backend,omitempty"`
	Phase    string    `json:"phase,omitempty"`
	Message  string    `json:"message,omitempty"`
	Outcome  string    `json:"outcome,omitempty"`
	Error    string    `json:"error,omitempty"`
	Started  int64     `json:"started,omitempty"`
	Finished int64     `json:"finished,omitempty"`
	Cells    []any     `json:"cells"`
	Networks []Network `json:"networks"`
}

type operatorScan struct {
	run controller
	dir string
}

func (o operatorScan) read() ScanState {
	s := ScanState{}
	if raw, err := os.ReadFile(filepath.Join(o.dir, scanStateName)); err == nil {
		json.Unmarshal(raw, &s)
	}
	if s.Cells == nil {
		s.Cells = []any{}
	}
	if s.Networks == nil {
		s.Networks = []Network{}
	}
	return s
}

func (o operatorScan) save(s ScanState) {
	raw, err := json.Marshal(s)
	if err != nil || os.MkdirAll(o.dir, 0o700) != nil {
		return
	}
	path := filepath.Join(o.dir, scanStateName)
	if os.WriteFile(path+".new", raw, 0o600) == nil {
		os.Rename(path+".new", path)
	}
}

func (o operatorScan) cancel() error {
	if err := os.MkdirAll(o.dir, 0o700); err != nil {
		return err
	}
	return os.WriteFile(filepath.Join(o.dir, scanCancelName), nil, 0o600)
}

// scanPlan checks the page's request: the radio (0 both, 1 NR, 2 LTE) and the time
// allowed for each radio's survey.
func scanPlan(data map[string]any) (control.Operation, error) {
	rat, _ := data["rat"].(float64)
	if rat != 0 && rat != 1 && rat != 2 {
		return control.Operation{}, control.Refusal{Code: "invalid_request", Message: "Choose LTE, NR or both."}
	}
	if data["backend"] == "accumulate" {
		guard, err := scan.Plan(data)
		if err != nil {
			return control.Operation{}, err
		}
		return control.Operation{Kind: scanName, Data: data, Disrupts: true, Settle: 90 * time.Second, Guard: guard, Summary: []string{"Repeat cell surveys within the selected time. Data may pause."}}, nil
	}
	secs := surveySeconds(data)
	radios := 1
	if rat == 0 {
		radios = 2
	}
	guard := time.Duration(radios)*(time.Duration(secs)*time.Second+surveyMargin) + 150*time.Second
	if guard < scanTimeout+150*time.Second {
		guard = scanTimeout + 150*time.Second
	}
	return control.Operation{Kind: scanName, Data: data, Disrupts: true, Settle: 90 * time.Second, Guard: guard,
		Summary: []string{fmt.Sprintf("Survey nearby cells for up to %d s per radio. Data may pause while the modem searches.", secs)}}, nil
}

// surveySeconds is the page's per-radio time, bounded to what the adapter accepts.
func surveySeconds(data map[string]any) int {
	v, ok := data["seconds"].(float64)
	if !ok || v != float64(int(v)) {
		return surveyDefault
	}
	if v < 10 {
		return 10
	}
	if v > 180 {
		return 180
	}
	return int(v)
}

// Work is the job. A stop request asks the running survey to cancel; cells already
// reported are kept.
func (o operatorScan) Work(t control.Task) contract.Outcome {
	if t.Data["backend"] == "accumulate" {
		// Keep the existing typed adapter and stop operation. The shared worker
		// owns the budget, merging and confirmation before another request.
		r := scan.Runner{Dir: o.dir, Survey: func(mask, secs int) (string, error) {
			out, _, err := o.surveyReply(strconv.Itoa(mask), secs)
			return out, err
		}}
		return r.Work(t)
	}
	rat, _ := t.Data["rat"].(float64)
	secs := surveySeconds(t.Data)
	os.Remove(filepath.Join(o.dir, scanCancelName))
	defer os.Remove(filepath.Join(o.dir, scanCancelName))
	state := ScanState{Running: true, Backend: "native", Phase: "surveying", Started: time.Now().Unix(),
		Message: "Surveying nearby cells", Cells: []any{}, Networks: []Network{}}
	o.save(state)
	t.Progress(state.Message)
	masks := map[float64][]string{0: {"4", "128"}, 1: {"128"}, 2: {"4"}}[rat]
	cells := []any{}
	stopped, failed := false, ""
	for _, mask := range masks {
		if stopped {
			break
		}
		radio := map[string]string{"4": "LTE", "128": "NR"}[mask]
		state.Phase, state.Message = radio, "Surveying "+radio+" cells"
		o.save(state)
		t.Progress(state.Message)
		got, stop, unavailable, err := o.survey(mask, secs)
		if unavailable && len(cells) == 0 {
			return o.operatorWork(t)
		}
		cells = append(cells, got...)
		stopped = stopped || stop
		if err != nil && failed == "" {
			failed = radio + ": " + err.Error()
		}
		state.Cells = cells
		o.save(state)
	}
	state.Running, state.Phase, state.Finished = false, "finished", time.Now().Unix()
	state.Cells = cells
	state.Message = fmt.Sprintf("%d cell records", len(cells))
	switch {
	case stopped:
		state.Outcome = "stopped"
		o.save(state)
		return contract.Outcome{Result: contract.ResultAcknowledged, Detail: "The scan ended early (stopped); " + state.Message + " saved."}
	case failed != "" && len(cells) == 0:
		state.Outcome, state.Error = "failed", "The survey did not complete ("+failed+")."
		o.save(state)
		return contract.Outcome{Result: contract.ResultFailed, Detail: state.Error}
	case failed != "":
		state.Outcome, state.Error = "partial", "Part of the survey did not complete ("+failed+")."
		o.save(state)
		return contract.Outcome{Result: contract.ResultVerified, Detail: state.Message + " saved; " + state.Error}
	}
	state.Outcome = "completed"
	o.save(state)
	return contract.Outcome{Result: contract.ResultVerified, Detail: state.Message + " saved."}
}

func (o operatorScan) surveyReply(mask string, secs int) (out string, stopped bool, runErr error) {
	ctx, cancel := context.WithTimeout(context.Background(), time.Duration(secs)*time.Second+surveyMargin)
	defer cancel()
	done := make(chan struct{})
	watcher := make(chan bool, 1)
	go func() {
		for {
			select {
			case <-done:
				watcher <- false
				return
			case <-time.After(250 * time.Millisecond):
			}
			if _, e := os.Stat(filepath.Join(o.dir, scanCancelName)); e == nil {
				// The helper cancels within about 8 s and still reports how it ended.
				sctx, scancel := context.WithTimeout(context.Background(), 10*time.Second)
				o.run(sctx, "scan-stop", "")
				scancel()
				watcher <- true
				return
			}
		}
	}()
	out, runErr = o.run(ctx, "scan-cells", mask+" "+strconv.Itoa(secs))
	close(done)
	stopped = <-watcher
	return
}

// survey runs one radio's survey. unavailable reports that the helper never started
// (for example not installed), so the caller can fall back to the operator search.
func (o operatorScan) survey(mask string, secs int) (cells []any, stopped, unavailable bool, err error) {
	out, stopped, runErr := o.surveyReply(mask, secs)
	started := false
	for _, line := range strings.Split(out, "\n") {
		line = strings.TrimSpace(line)
		switch {
		case line == "STARTED":
			started = true
		case strings.HasPrefix(line, "SCAN "):
			raw, e := hex.DecodeString(strings.TrimSpace(line[5:]))
			if e != nil {
				err = errors.New("unreadable survey reply")
				continue
			}
			got, _, e := core.DecodeNativeNetworkScan(raw)
			if e != nil {
				err = errors.New("undecodable survey reply")
				continue
			}
			for _, c := range got {
				cells = append(cells, c)
			}
		}
	}
	if !started && runErr != nil {
		return nil, stopped, !stopped, runErr
	}
	if runErr != nil && err == nil {
		err = errors.New("the survey end was not confirmed")
	}
	return cells, stopped, false, err
}

// operatorWork is the fallback where the survey helper is not installed.
func (o operatorScan) operatorWork(t control.Task) contract.Outcome {
	rat, _ := t.Data["rat"].(float64)
	state := ScanState{Running: true, Backend: "operators", Phase: "searching", Started: time.Now().Unix(),
		Message: "Searching for networks (up to about three minutes)", Cells: []any{}, Networks: []Network{}}
	o.save(state)
	t.Progress(state.Message)
	ctx, cancel := context.WithTimeout(context.Background(), scanTimeout)
	defer cancel()
	stopped := make(chan struct{})
	go func() {
		for ctx.Err() == nil {
			if _, err := os.Stat(filepath.Join(o.dir, scanCancelName)); err == nil {
				close(stopped)
				cancel()
				return
			}
			time.Sleep(time.Second)
		}
	}()
	out, err := o.run(ctx, "scan-operators", "")
	state.Running, state.Phase, state.Finished = false, "finished", time.Now().Unix()
	select {
	case <-stopped:
		state.Outcome, state.Message = "stopped", "The search was stopped before the modem answered."
		o.save(state)
		return contract.Outcome{Result: contract.ResultAcknowledged, Detail: "The scan ended early (stopped)."}
	default:
	}
	if err != nil {
		state.Outcome, state.Error, state.Message = "failed", "The modem did not complete the search.", "No networks found."
		o.save(state)
		return contract.Outcome{Result: contract.ResultFailed, Detail: state.Error}
	}
	nets := filterRAT(parseOperators(out), rat)
	state.Networks, state.Outcome = nets, "completed"
	state.Message = fmt.Sprintf("%d networks", len(nets))
	o.save(state)
	return contract.Outcome{Result: contract.ResultVerified, Detail: state.Message + " saved."}
}

var copsEntry = regexp.MustCompile(`\((\d),"([^"]*)","([^"]*)","(\d{5,6})"(?:,(\d+))?\)`)

// 3GPP TS 27.007 <AcT> values.
var copsRAT = map[string]string{"0": "GSM", "2": "UMTS", "7": "LTE", "10": "LTE", "11": "NR", "12": "NR", "13": "NR"}
var copsStatus = map[string]string{"0": "unknown", "1": "available", "2": "current", "3": "forbidden"}

// parseOperators reads a +COPS=? answer: (stat,"long","short","numeric"[,AcT]) entries,
// then the supported modes and formats, which are not networks.
func parseOperators(out string) []Network {
	nets := []Network{}
	seen := map[string]bool{}
	for _, m := range copsEntry.FindAllStringSubmatch(out, -1) {
		rat := copsRAT[m[5]]
		if rat == "" {
			rat = "unknown"
			if m[5] == "" {
				rat = "LTE"
			}
		}
		name := m[2]
		if name == "" {
			name = m[3]
		}
		key := m[4] + "/" + rat
		if seen[key] {
			continue
		}
		seen[key] = true
		nets = append(nets, Network{PLMN: m[4], Operator: printable(name), RAT: rat, Status: copsStatus[m[1]]})
	}
	return nets
}

func filterRAT(nets []Network, rat float64) []Network {
	want := map[float64]string{1: "NR", 2: "LTE"}[rat]
	if want == "" {
		return nets
	}
	out := []Network{}
	for _, n := range nets {
		if n.RAT == want {
			out = append(out, n)
		}
	}
	return out
}

func printable(s string) string {
	s = strings.Map(func(r rune) rune {
		if r < ' ' || r > '~' {
			return -1
		}
		return r
	}, s)
	if len(s) > 40 {
		s = s[:40]
	}
	return strings.TrimSpace(s)
}
