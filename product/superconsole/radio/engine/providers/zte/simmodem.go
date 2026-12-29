//go:build simmodem

package zte

import (
	"errors"
	"os"
	"path/filepath"
	"strconv"
	"time"

	"modemctl/contract"
	"modemctl/control"
	"modemctl/mc7510/celllist"
	"modemctl/mc7510/modem"
	"modemctl/mc7510/sim"
	"modemctl/mc7510/whitelist"
	"modemctl/mc7510/write"
	"modemctl/mipc/scan"
	"modemctl/providers/mtkendc"
)

// offline answers no reads, so that this build can never reach a real modem.
type offline struct{}

func (offline) Call(string, string, ...string) (map[string]any, error) {
	return nil, errors.New("simulated build")
}
func (offline) Read(string) (string, error)  { return "", errors.New("simulated build") }
func (offline) Query(string) (string, error) { return "", errors.New("simulated build") }

// simulated plans whatever a scenario asks for. Real validation arrives with each
// operation type in R4.
func simulated(kind string, data map[string]any, state control.State) (control.Operation, error) {
	op := control.Operation{Kind: kind, Summary: []string{"Change simulated settings"}, Unproven: control.Acknowledge,
		Polls: 4, Interval: 10 * time.Millisecond, Settle: 60 * time.Millisecond}
	if v, _ := data["unproven"].(string); v != "" {
		op.Unproven = v
	}
	op.Disrupts, _ = data["disrupts"].(bool)
	if ms, _ := data["guard_ms"].(float64); ms > 0 {
		op.Guard = time.Duration(ms) * time.Millisecond
	}
	changes, _ := data["changes"].([]any)
	for _, c := range changes {
		pair, _ := c.([]any)
		if len(pair) == 2 {
			key, _ := pair[0].(string)
			value, _ := pair[1].(string)
			op.Changes = append(op.Changes, contract.Change{Key: key, From: state[key], To: value})
		}
	}
	return op, nil
}

func tick() time.Duration {
	if ms, err := strconv.Atoi(os.Getenv("SC_SIM_TICK_MS")); err == nil {
		return time.Duration(ms) * time.Millisecond
	}
	return 5 * time.Millisecond
}

// firmware runs the real device and planners against a simulated ZTE, at a test's pace.
func firmware(dir string) (modem.Modem, *control.Engine, write.Device) {
	z := sim.ZTE{Dir: dir}
	scans = &scan.Runner{Helper: os.Getenv("SC_SIM_HELPER"), Dir: filepath.Join(dir, "scan"), Marker: filepath.Join(dir, "unconfirmed")}
	lists = &whitelist.Store{M: z, Root: filepath.Join(dir, "vendor"), Dir: filepath.Join(dir, "whitelist"), Boot: filepath.Join(dir, "boot_id")}
	d := write.Device{M: z, Enabled: filepath.Join(dir, "enabled"), Boot: filepath.Join(dir, "boot_id"), Scans: scans}
	plans := func(kind string, data map[string]any, state control.State) (control.Operation, error) {
		op, err := d.Plan(kind, data, state)
		op.Interval, op.Settle = 10*time.Millisecond, 120*time.Millisecond
		return op, err
	}
	lockLists = &celllist.Runner{M: z, Helper: os.Getenv("SC_SIM_HELPER"), Dir: filepath.Join(dir, "celllist"), Connected: d.Connected, Settle: 120 * time.Millisecond, Poll: 10 * time.Millisecond}
	workers := map[string]control.Worker{mtkendc.Kind: d.EnforceENDC, "cell_list": lockLists.Work, "scan": scans.Work, "wl_build": lists.Build, "wl_clear_build": lists.BuildClear, "wl_preview": lists.Preview, "wl_deploy": lists.Deploy}
	return z, &control.Engine{Store: control.Store{Dir: filepath.Join(dir, "journal"), Keep: 8}, Device: d, Plans: plans, Spawn: spawn, Tick: tick(), Workers: workers}, d
}

func open() (modem.Modem, bool) {
	dir := os.Getenv("SC_SIM_DIR")
	if dir == "" {
		return nil, false
	}
	if os.Getenv("SC_SIM_ZTE") != "" {
		var (
			m modem.Modem
			d write.Device
		)
		m, engine, d = firmware(dir)
		device = d
		return m, true
	}
	engine = &control.Engine{Store: control.Store{Dir: filepath.Join(dir, "journal"), Keep: 8}, Device: sim.Device{Dir: dir},
		Plans: simulated, Spawn: spawn, Tick: tick()}
	return offline{}, true
}
