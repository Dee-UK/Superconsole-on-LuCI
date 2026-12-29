package write

import (
	"fmt"
	"slices"
	"strconv"
	"strings"
	"time"

	"modemctl/contract"
	"modemctl/control"
	"modemctl/mc7510/cellular"
	"modemctl/mc7510/read"
	"modemctl/mipc/celllist"
	"modemctl/mipc/scan"
	"modemctl/providers/mtkendc"
)

// Bounds, from the old driver's retained polling.
const (
	bandPolls     = 8
	bandInterval  = 750 * time.Millisecond
	modePolls     = 20
	modeInterval  = 500 * time.Millisecond
	antennaPolls  = 8
	cellPolls     = 8
	reconnectWait = 90 * time.Second
	lockWait      = 120 * time.Second
	whitelistWait = 120 * time.Second
	cellListWait  = 240 * time.Second
)

var routerModes = map[string]string{"auto": "auto", "directional": "front_directional", "wide": "rear_directional", "omni": "omni"}

var notEnabled = control.Refusal{Code: "not_enabled", Message: "This change is not enabled on this modem yet."}

func numbers(list string) ([]int, error) {
	out := []int{}
	for _, part := range strings.Split(list, ",") {
		n, err := strconv.Atoi(strings.TrimSpace(part))
		if err != nil {
			return nil, fmt.Errorf("band %q", part)
		}
		out = append(out, n)
	}
	return out, nil
}

// bandList is a page's list, checked against what the modem supports. A band the
// modem already allows stays valid even if it is not on the list, because hidden
// bands appear there. An empty list is refused, as it would leave no way to attach.
func bandList(data map[string]any, key, label string, supported []int, current string) (string, bool, error) {
	raw, given := data[key]
	if !given {
		return "", false, nil
	}
	list, ok := raw.([]any)
	if !ok || len(list) == 0 {
		return "", false, control.Invalid("%s must keep at least one band.", label)
	}
	allowed, _ := numbers(current)
	bands := make([]int, 0, len(list))
	for _, v := range list {
		n, ok := v.(float64)
		band := int(n)
		if !ok || n != float64(band) || (!slices.Contains(supported, band) && !slices.Contains(allowed, band)) {
			return "", false, control.Invalid("%s: %v is not a supported band.", label, v)
		}
		bands = append(bands, band)
	}
	return join(bands), true, nil
}

func shownBands(prefix, list string) string {
	parts := strings.Split(list, ",")
	for i := range parts {
		parts[i] = prefix + parts[i]
	}
	return strings.Join(parts, ", ")
}

func summary(label, prefix, from, to string) string {
	if from == to {
		return label + ": " + shownBands(prefix, to) + " (sent again)"
	}
	return label + ": " + shownBands(prefix, from) + " → " + shownBands(prefix, to)
}

func modeLabel(id string) string {
	for _, m := range read.Modes {
		if m.ID == id {
			return m.Label
		}
	}
	return id
}

// Plan turns a page's request into an operation. It reads nothing itself.
func (d Device) Plan(kind string, data map[string]any, state control.State) (control.Operation, error) {
	switch kind {
	case APN, Roaming, "cellular_restore":
		gate := kind
		if kind == "cellular_restore" {
			gate = APN
		}
		if !d.enabled()[gate] || d.CellularDir == "" {
			return control.Operation{}, notEnabled
		}
		return (cellular.Device{M: d.M, Dir: d.CellularDir}).Plan(kind, data, state)
	case "config":
		return d.config(data, state)
	case "cells":
		return d.cells(data, state)
	case "antenna":
		return d.antenna(data, state)
	case "reboot":
		return d.reboot(state)
	case "cell_list":
		return d.cellList(data)
	case "scan":
		return d.survey(data)
	case mtkendc.Kind:
		if !d.Allowed(Whitelist) {
			return control.Operation{}, notEnabled
		}
		return mtkendc.Plan(data)
	case "wl_build", "wl_clear_build", "wl_preview", "wl_deploy":
		if !d.enabled()[Whitelist] {
			return control.Operation{}, notEnabled
		}
		return control.Operation{Kind: kind, Data: data, Guard: whitelistWait}, nil
	}
	return control.Operation{}, control.Refusal{Code: "unsupported_change", Message: "This change is not available."}
}

// config covers mode and bands. Bands go first so that a new mode attaches with the
// new lists. Reapply names settings to send even though they match, because each
// write test starts by re-applying the current value.
func (d Device) config(data map[string]any, state control.State) (control.Operation, error) {
	on := d.enabled()
	op := control.Operation{Kind: "config", Disrupts: true, Unproven: control.Acknowledge, Polls: bandPolls, Interval: bandInterval, Settle: reconnectWait}
	again := func(key string) bool {
		list, _ := data["reapply"].([]any)
		return slices.Contains(list, any(key))
	}
	lte, wantLTE, err := bandList(data, "lte", "4G LTE bands", read.LTEBands, state[keyLTE])
	if err != nil {
		return op, err
	}
	sides := strings.SplitN(state[keyNR], "/", 2)
	if len(sides) != 2 {
		return op, control.Refusal{Code: "backend_unavailable", Message: "The modem's 5G bands could not be read."}
	}
	sa, wantSA, err := bandList(data, "nr_sa", "5G SA bands", read.NRBands, sides[0])
	if err != nil {
		return op, err
	}
	nsa, wantNSA, err := bandList(data, "nr_nsa", "5G NSA bands", read.NRBands, sides[1])
	if err != nil {
		return op, err
	}
	if !wantSA {
		sa = sides[0]
	}
	if !wantNSA {
		nsa = sides[1]
	}
	if wantLTE && (lte != state[keyLTE] || again(keyLTE)) {
		if !on[Bands] {
			return op, notEnabled
		}
		op.Changes = append(op.Changes, contract.Change{Key: keyLTE, From: state[keyLTE], To: lte})
		op.Summary = append(op.Summary, summary("4G LTE bands", "B", state[keyLTE], lte))
	}
	if nr := sa + "/" + nsa; nr != state[keyNR] || again(keyNR) {
		if !on[Bands] {
			return op, notEnabled
		}
		op.Changes = append(op.Changes, contract.Change{Key: keyNR, From: state[keyNR], To: nr})
		if sa != sides[0] || nsa == sides[1] {
			op.Summary = append(op.Summary, summary("5G SA bands", "N", sides[0], sa))
		}
		if nsa != sides[1] || sa == sides[0] {
			op.Summary = append(op.Summary, summary("5G NSA bands", "N", sides[1], nsa))
		}
	}
	if mode, _ := data["mode"].(string); mode != "" && (mode != state[keyMode] || again(keyMode)) {
		if !on[Mode] {
			return op, notEnabled
		}
		if !slices.ContainsFunc(read.Modes, func(m contract.ModeOption) bool { return m.ID == mode }) {
			return op, control.Invalid("%q is not a radio mode.", mode)
		}
		op.Changes = append(op.Changes, contract.Change{Key: keyMode, From: state[keyMode], To: mode})
		op.Summary = append(op.Summary, "Radio mode: "+modeLabel(state[keyMode])+" → "+modeLabel(mode))
		op.Unproven, op.Polls, op.Interval = control.Restore, modePolls, modeInterval
	}
	return op, nil
}

// cells sets one slot, or clears them all. Clearing goes through the setters one by
// one and never through nwinfo_reset_band_cell_setting, which also resets bands. ZTE's
// wrapper restarts the radio, so each of these takes the connection down. A lock
// proves itself or stays acknowledged, so it is not restored for that alone.
func (d Device) cells(data map[string]any, state control.State) (control.Operation, error) {
	if !d.enabled()[Cells] {
		return control.Operation{}, notEnabled
	}
	op := control.Operation{Kind: "cells", Disrupts: true, PreserveOnDisconnect: true, Unproven: control.Acknowledge, Polls: cellPolls, Interval: bandInterval, Settle: lockWait,
		Fallback: map[string]string{keyLockSA: noNRLock}}
	if clear, _ := data["clear"].(bool); clear && control.Field(data, "slot") != "" {
		switch control.Field(data, "slot") {
		case "lte":
			op.Changes = []contract.Change{{Key: keyLockLTE, From: state[keyLockLTE], To: noLTELock}}
		case "nr_nsa":
			op.Changes = []contract.Change{{Key: keyLockNSA, From: state[keyLockNSA], To: noNRLock}}
		case "nr_sa":
			op.Changes = []contract.Change{{Key: keyLockSA, To: noNRLock}}
		default:
			return op, control.Invalid("Choose a lock.")
		}
		op.Summary = []string{"Remove this cell lock. Bands and mode are unchanged."}
		return op, nil
	}
	if clear, _ := data["clear"].(bool); clear {
		if state[keyLockLTE] != noLTELock {
			op.Changes = append(op.Changes, contract.Change{Key: keyLockLTE, From: state[keyLockLTE], To: noLTELock})
		}
		if state[keyLockNSA] != noNRLock {
			op.Changes = append(op.Changes, contract.Change{Key: keyLockNSA, From: state[keyLockNSA], To: noNRLock})
		}
		op.Changes = append(op.Changes, contract.Change{Key: keyLockSA, To: noNRLock})
		op.Summary = []string{"Clear the cell locks. Bands and mode are unchanged."}
		return op, nil
	}
	maxPCI, maxChannel := 1007, 3279165
	slot := control.Field(data, "slot")
	if slot == "lte" {
		maxPCI, maxChannel = 503, 262143
	}
	pci, err := control.Number(control.Field(data, "pci"), "PCI", 0, maxPCI)
	if err != nil {
		return op, err
	}
	channel, err := control.Number(control.Field(data, "channel"), "Channel", 0, maxChannel)
	if err != nil {
		return op, err
	}
	if pci == "0" && channel == "0" {
		return op, control.Invalid("Use Clear to remove a cell lock.")
	}
	switch slot {
	case "lte":
		to := pci + "," + channel
		op.Changes = []contract.Change{{Key: keyLockLTE, From: state[keyLockLTE], To: to}}
		op.Summary = []string{"Lock 4G LTE to PCI " + pci + ", EARFCN " + channel}
	case "nr_nsa":
		band, err := control.Number(strings.TrimPrefix(strings.ToUpper(control.Field(data, "band")), "N"), "Band", 1, 1024)
		if err != nil {
			return op, err
		}
		to := pci + "," + channel + "," + band
		op.Changes = []contract.Change{{Key: keyLockNSA, From: state[keyLockNSA], To: to}}
		op.Summary = []string{"Lock 5G NSA to N" + band + ", PCI " + pci + ", ARFCN " + channel}
	case "nr_sa":
		scs := control.Field(data, "scs")
		if !slices.Contains([]string{"15", "30", "60", "120"}, scs) {
			return op, control.Invalid("A 5G SA lock needs a subcarrier spacing.")
		}
		op.Changes = []contract.Change{{Key: keyLockSA, To: pci + "," + channel + "," + scs}}
		op.Summary = []string{"Lock 5G SA to PCI " + pci + ", ARFCN " + channel + ", SCS " + scs + " kHz. This slot has no readback."}
	default:
		return op, control.Invalid("Choose a lock.")
	}
	return op, nil
}

// cellList replaces the modem's native list, which has no prior state to restore and
// no readback, so it is a Task. It shares the scan's channel, and so its checks.
func (d Device) cellList(data map[string]any) (control.Operation, error) {
	if !d.enabled()[CellsMulti] {
		return control.Operation{}, notEnabled
	}
	req, err := celllist.Parse(data)
	if err != nil {
		return control.Operation{}, control.Invalid("%s", err.Error())
	}
	if d.Scans != nil {
		if err := d.Scans.Check(); err != nil {
			return control.Operation{}, err
		}
	}
	summary := []string{"Clear the multi-cell list. Standard cell locks may also change."}
	if !req.Clear {
		summary = []string{"Replace the multi-cell list. The modem may accept only part of it."}
		for _, c := range req.Cells {
			line := map[string]string{"lte": "4G LTE", "nr": "5G NR"}[c.RAT] + ", channel " + c.Channel
			if c.PCI != "" && c.PCI != "any" {
				line += ", PCI " + c.PCI
			}
			if c.Band != "" {
				line += ", band " + c.Band
			}
			summary = append(summary, line)
		}
	}
	return control.Operation{Kind: "cell_list", Data: data, Summary: summary, Disrupts: true, Interval: 2 * time.Second, Settle: reconnectWait, Guard: cellListWait}, nil
}

func (d Device) antenna(data map[string]any, state control.State) (control.Operation, error) {
	if !d.enabled()[Antenna] {
		return control.Operation{}, notEnabled
	}
	mode := control.Field(data, "mode")
	if _, ok := routerModes[mode]; !ok {
		return control.Operation{}, control.Invalid("%q is not an antenna mode.", mode)
	}
	return control.Operation{Kind: "antenna", Unproven: control.Restore, Polls: antennaPolls, Interval: modeInterval,
		Summary: []string{"Antenna: " + state[keyAntenna] + " → " + mode},
		Changes: []contract.Change{{Key: keyAntenna, From: state[keyAntenna], To: mode}}}, nil
}

// survey disturbs the connection, so its recovery is checked, but it changes no setting.
func (d Device) survey(data map[string]any) (control.Operation, error) {
	if !d.enabled()[Scan] {
		return control.Operation{}, notEnabled
	}
	guard, err := scan.Plan(data)
	if err != nil {
		return control.Operation{}, err
	}
	if d.Scans != nil {
		if err := d.Scans.Check(); err != nil {
			return control.Operation{}, err
		}
	}
	return control.Operation{Kind: "scan", Data: data, Disrupts: true, Interval: 2 * time.Second, Settle: reconnectWait, Guard: guard}, nil
}

func (d Device) reboot(state control.State) (control.Operation, error) {
	if !d.enabled()[Reboot] {
		return control.Operation{}, notEnabled
	}
	return control.Operation{Kind: "reboot", Unproven: control.Acknowledge, Polls: 1, Restarts: true,
		Summary: []string{"Restart the modem. Every connection through it will drop."},
		Changes: []contract.Change{{Key: keyBoot, From: state[keyBoot]}}}, nil
}
