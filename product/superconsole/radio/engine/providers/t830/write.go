package t830

// Radio changes on the T830: one cell lock, the RAT mode and the LTE band list. Every
// change goes through the shared control engine (plan, submit, apply, read back,
// restore), and a type of change exists only once it is named in the enabled file, one
// per line, after its own live test. A new install changes nothing.
//
// The modem is reached only through the platform's typed control adapter
// (ControlPath): this package names operations and numbers, never modem commands.

import (
	"bufio"
	"context"
	"encoding/json"
	"fmt"
	"net"
	"os"
	"slices"
	"strconv"
	"strings"
	"time"

	"modemctl/contract"
	"modemctl/control"
	"modemctl/mtkphy"
	"modemctl/providers/mtkendc"
)

// Types of change, each enabled separately.
const (
	ChangeCells = "cells"
	ChangeMode  = "mode"
	ChangeBands = "bands"
)

// Settings the engine reads, writes and restores.
const (
	keyLock = "lock" // "0", or "7,ARFCN,PCI" (LTE) / "11,ARFCN,PCI" (NR)
	keyMode = "mode" // the ERAT mode number; "19+sa" is 4G/5G with 5G SA allowed
	keyLTE  = "lte"  // comma-separated LTE bands
	keyNR   = "nr"   // comma-separated NR bands (one list shared by SA and NSA)
)

// Paths; tests override them.
var (
	DataDir     = "/etc/superconsole/t830"
	EnabledFile = "/etc/superconsole/t830/enabled"
)

// Modes are the heritage ER701 UI's four plus 4G/5G NSA (owner choice, 8 Dec 2026):
// 4G/5G is offered with 5G SA off (NSA) and on (SA and NSA), and SA only turns SA on.
// The 5G SA setting (AT+E5GOPT bit 2) was found off on nsmith1979's unit. No other ERAT number
// is ever written.
var Modes = []contract.ModeOption{
	{ID: "lte", Label: "4G only"},
	{ID: "lte_nr_nsa", Label: "4G / 5G NSA"},
	{ID: "lte_nr", Label: "4G / 5G (SA and NSA)"},
	{ID: "nr_sa", Label: "5G SA only"},
	{ID: "umts_lte_nr", Label: "3G / 4G / 5G"},
}

// modeNumbers maps a mode to its state value: the ERAT number, with "+sa" when the mode
// also sets 5G SA on. SA only always has SA on; 4G only and 3G/4G/5G leave it as it is.
var modeNumbers = map[string]string{"lte": "3", "lte_nr_nsa": "19", "lte_nr": "19+sa", "nr_sa": "15", "umts_lte_nr": "21"}

func modeID(number string) string {
	for id, n := range modeNumbers {
		if n == number {
			return id
		}
	}
	return ""
}

func modeLabel(id string) string {
	for _, m := range Modes {
		if m.ID == id {
			return m.Label
		}
	}
	if id == "" {
		return "not one of the offered modes"
	}
	return id
}

var notEnabled = control.Refusal{Code: "not_enabled", Message: "This change is not enabled on this modem yet."}

// enabled reads the gate. A missing file enables nothing.
func enabled() map[string]bool {
	on := map[string]bool{}
	f, err := os.Open(EnabledFile)
	if err != nil {
		return on
	}
	defer f.Close()
	s := bufio.NewScanner(f)
	for s.Scan() {
		if k := strings.TrimSpace(s.Text()); k != "" && !strings.HasPrefix(k, "#") {
			on[k] = true
		}
	}
	return on
}

// Device is the T830 behind the control adapter.
type Device struct {
	Run controller
	// Serving reads the cells in use (the status read). Nil leaves a stored lock
	// unproven by the cells in use.
	Serving func() ([]servingCell, error)
	// Hold is how long a matched lock must still be in use when read again. Zero means
	// lockHold; tests set a tiny value.
	Hold time.Duration
}

// lockHold: observed 8 Dec 2026 (Three SIM, product-lock-timeline): after the radio
// restart the modem registered on the locked cell and about 2 s later the network moved
// it to another band's cell (EN-DC anchor) while the lock stayed stored. One matching read
// is not proof; the cell must still be in use this much later.
const lockHold = 20 * time.Second

// servingCell is one carrier from the status read: its role (pcc, scc, pscell, nr_scc),
// network type, downlink channel and PCI.
type servingCell struct {
	Role, RAT    string
	Channel, PCI int
}

// Proves shows a cell lock in force: the modem stores the request whether or not it obeys
// it, so a lock is proven only when the locked cell is the one in use (the 4G primary for
// an LTE lock; the 5G primary or secondary cell for an NR lock). Clearing a lock and the
// other settings need no more than their readback.
func (d Device) Proves(c contract.Change) (bool, error) {
	if c.Key != keyLock || c.To == "0" || d.Serving == nil {
		return true, nil
	}
	f := strings.Split(c.To, ",")
	if len(f) != 3 {
		return false, nil
	}
	channel, err1 := strconv.Atoi(f[1])
	pci, err2 := strconv.Atoi(f[2])
	if err1 != nil || err2 != nil {
		return false, nil
	}
	inUse := func() (bool, error) {
		cells, err := d.Serving()
		if err != nil {
			return false, err
		}
		for _, s := range cells {
			lte := f[0] == "7" && s.RAT == "LTE" && s.Role == "pcc"
			nr := f[0] == "11" && s.RAT == "NR" && (s.Role == "pcc" || s.Role == "pscell")
			if (lte || nr) && s.Channel == channel && s.PCI == pci {
				return true, nil
			}
		}
		return false, nil
	}
	if ok, err := inUse(); !ok || err != nil {
		return false, err
	}
	hold := d.Hold
	if hold == 0 {
		hold = lockHold
	}
	time.Sleep(hold)
	return inUse()
}

// servingCells reduces a status reply to the carriers the modem is registered through: a
// carrier counts only when it is also among the status's serving cells, which the reader
// fills only while the modem reports itself registered. Observed 8 Dec 2026 (Three SIM,
// lock to a shared VodafoneThree cell): the job reported verified, yet a few minutes later
// the modem was registered on another cell with the lock still stored. Why the modem left
// the locked cell is not yet known; this check at least stops an unregistered carrier
// read from proving a lock.
func servingCells(r response) ([]servingCell, error) {
	if !r.OK {
		return nil, fmt.Errorf("status unavailable")
	}
	buf, err := json.Marshal(r.Value)
	if err != nil {
		return nil, err
	}
	type carrier struct {
		Role    string `json:"role"`
		RAT     string `json:"rat"`
		Channel struct {
			DL struct {
				Value *int `json:"value"`
			} `json:"dl"`
		} `json:"channel"`
		Identity struct {
			PCI *int `json:"pci"`
		} `json:"identity"`
	}
	var v struct {
		Serving  []carrier `json:"serving"`
		Carriers []carrier `json:"carriers"`
	}
	if err := json.Unmarshal(buf, &v); err != nil {
		return nil, err
	}
	registered := map[[3]any]bool{}
	for _, c := range v.Serving {
		if c.Channel.DL.Value != nil && c.Identity.PCI != nil {
			registered[[3]any{c.RAT, *c.Channel.DL.Value, *c.Identity.PCI}] = true
		}
	}
	out := []servingCell{}
	for _, c := range v.Carriers {
		if c.Channel.DL.Value != nil && c.Identity.PCI != nil && registered[[3]any{c.RAT, *c.Channel.DL.Value, *c.Identity.PCI}] {
			out = append(out, servingCell{Role: c.Role, RAT: c.RAT, Channel: *c.Channel.DL.Value, PCI: *c.Identity.PCI})
		}
	}
	return out, nil
}

// platformServing reads the cells in use through the platform reader, bounded like a
// status call.
func platformServing(read func(context.Context, string) (string, error)) func() ([]servingCell, error) {
	return func() ([]servingCell, error) {
		ctx, cancel := context.WithTimeout(context.Background(), 18*time.Second)
		defer cancel()
		return servingCells(decodeStatus(readRadio(ctx, read)))
	}
}

func (d Device) call(timeout time.Duration, op string, args ...string) (string, error) {
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	return d.Run(ctx, op, strings.Join(args, " "))
}

// state is the adapter's read: lock=, rat=, bands=, and hybrid= and nropt= when the
// modem answers.
type modemState struct{ lock, rat, bands, hybrid, nropt string }

func (d Device) read() (modemState, error) {
	out, err := d.call(20*time.Second, "state")
	if err != nil {
		return modemState{}, err
	}
	var s modemState
	for _, line := range strings.Split(out, "\n") {
		k, v, _ := strings.Cut(strings.TrimSpace(line), "=")
		switch k {
		case "lock":
			s.lock = v
		case "rat":
			s.rat = v
		case "bands":
			s.bands = v
		case "hybrid":
			s.hybrid = v
		case "nropt":
			s.nropt = v
		}
	}
	if s.lock == "" || s.rat == "" || s.bands == "" {
		return s, fmt.Errorf("incomplete modem state")
	}
	return s, nil
}

// lockValue reduces an EMMCHLCK reply to the setting: "0", or "ACT,ARFCN,PCI".
func lockValue(reply string) (string, bool) {
	f := strings.Split(strings.ReplaceAll(reply, " ", ""), ",")
	if len(f) == 1 && f[0] == "0" {
		return "0", true
	}
	if len(f) >= 5 && f[0] != "0" && (f[1] == "7" || f[1] == "11") && digits(f[3]) && digits(f[4]) {
		return f[1] + "," + f[3] + "," + f[4], true
	}
	return "", false
}

// modeState is the mode's state value from the ERAT values and the 5G options. 4G/5G
// with unreadable 5G options is left unknown, because NSA and SA-and-NSA differ only there.
func modeState(rat, nropt string) (string, bool) {
	m, ok := modeValue(rat)
	if !ok || m != "19" {
		return m, ok
	}
	opt, err := strconv.Atoi(strings.TrimSpace(nropt))
	if err != nil || opt < 0 {
		return "", false
	}
	if opt&2 != 0 {
		return "19+sa", true
	}
	return "19", true
}

func modeValue(reply string) (string, bool) {
	f := strings.Split(strings.ReplaceAll(reply, " ", ""), ",")
	if len(f) >= 3 && digits(f[2]) {
		return f[2], true
	}
	return "", false
}

func digits(s string) bool {
	if s == "" || len(s) > 10 {
		return false
	}
	for _, r := range s {
		if r < '0' || r > '9' {
			return false
		}
	}
	return true
}

func join(list []int) string {
	parts := make([]string, len(list))
	for i, n := range list {
		parts[i] = strconv.Itoa(n)
	}
	return strings.Join(parts, ",")
}

func numbers(list string) []int {
	out := []int{}
	for _, p := range strings.Split(list, ",") {
		if n, err := strconv.Atoi(strings.TrimSpace(p)); err == nil {
			out = append(out, n)
		}
	}
	return out
}

// Read is the engine's view of the settings. A setting that cannot be parsed is left
// out, so it is never planned against.
func (d Device) Read() (control.State, error) {
	s, err := d.read()
	if err != nil {
		return nil, err
	}
	state := control.State{}
	if v, ok := lockValue(s.lock); ok {
		state[keyLock] = v
	}
	if v, ok := modeState(s.rat, s.nropt); ok {
		state[keyMode] = v
	}
	if b, err := mtkphy.ParseEPBSE("+EPBSE: " + s.bands); err == nil {
		state[keyLTE] = join(b.LTEBands)
	}
	// The T830 keeps one NR list for SA and NSA; a modem with separate lists is not
	// planned against.
	if h, err := mtkphy.ParseEPBSEH("+EPBSEH: " + s.hybrid); err == nil && !h.HasSeparateNSA {
		state[keyNR] = join(h.NRSABands)
	}
	return state, nil
}

// Write sends one setting through the adapter and checks the adapter's readback.
func (d Device) Write(key, value string) error {
	switch key {
	case keyLock:
		args := []string{"0"}
		if value != "0" {
			args = strings.Split(value, ",")
			if len(args) != 3 {
				return fmt.Errorf("invalid lock %q", value)
			}
		}
		// A lock change restarts the radio (off, then on, retried): up to about 45 s.
		out, err := d.call(75*time.Second, "set-cell-lock", args...)
		if err != nil {
			return err
		}
		if v, ok := lockValue(out); !ok || v != value {
			return fmt.Errorf("lock readback %q", out)
		}
		return nil
	case keyMode:
		// 4G/5G and SA only also set 5G SA, which restarts the radio when it changes.
		var out string
		var err error
		switch value {
		case "15":
			out, err = d.call(75*time.Second, "set-mode-sa", "15", "1")
		case "19":
			out, err = d.call(75*time.Second, "set-mode-sa", "19", "0")
		case "19+sa":
			out, err = d.call(75*time.Second, "set-mode-sa", "19", "1")
		default:
			out, err = d.call(30*time.Second, "set-mode", value)
		}
		if err != nil {
			return err
		}
		rat, opt, _ := strings.Cut(out, ";")
		got, ok := modeValue(rat)
		if ok && value != "3" && value != "21" {
			got, ok = modeState(rat, opt)
		}
		if !ok || got != value {
			return fmt.Errorf("mode readback %q", out)
		}
		return nil
	case keyLTE:
		s, err := d.read()
		if err != nil {
			return err
		}
		current, err := mtkphy.ParseEPBSE("+EPBSE: " + s.bands)
		if err != nil {
			return err
		}
		cmd, err := mtkphy.EPBSECommand(current, numbers(value))
		if err != nil {
			return err
		}
		_, fields, _ := strings.Cut(cmd, "=")
		out, err := d.call(30*time.Second, "set-bands", strings.Split(fields, ",")...)
		if err != nil {
			return err
		}
		b, err := mtkphy.ParseEPBSE("+EPBSE: " + out)
		if err != nil || join(b.LTEBands) != value {
			return fmt.Errorf("band readback %q", out)
		}
		return nil
	case keyNR:
		s, err := d.read()
		if err != nil {
			return err
		}
		current, err := mtkphy.ParseEPBSEH("+EPBSEH: " + s.hybrid)
		if err != nil || current.HasSeparateNSA {
			return fmt.Errorf("NR bands unreadable")
		}
		mask, err := mtkphy.EncodePackedBandMask(numbers(value), len(current.NRShared)/8)
		if err != nil {
			return err
		}
		out, err := d.call(30*time.Second, "set-nr-bands", mask)
		if err != nil {
			return err
		}
		h, err := mtkphy.ParseEPBSEH("+EPBSEH: " + out)
		if err != nil || join(h.NRSABands) != value || h.LTEPacked != current.LTEPacked {
			return fmt.Errorf("NR band readback %q", out)
		}
		return nil
	}
	return fmt.Errorf("unknown setting %q", key)
}

// Connected is whether a modem data interface is up, running and holds an IPv4
// address, which netifd assigns only once the session is back. The CCMNI devices are
// raw IP and report operstate "unknown", so operstate cannot be used (observed 8 Dec:
// a cell lock was restored as "connection did not return" while the link was up).
// Any IPv4 address counts, link-local included: in IPv4 passthrough the carrier
// address belongs to the LAN client and netifd's scpassthrough protocol gives the
// modem interface only its link-local placeholder, once the session is back
// (observed 15 Dec: a cell list applied in passthrough reported "connection did
// not return"). Nothing else assigns addresses to CCMNI devices.
func (d Device) Connected() (bool, error) {
	ifaces, err := Interfaces()
	if err != nil {
		return false, err
	}
	for _, i := range ifaces {
		if !strings.HasPrefix(i.Name, "ccmni") || i.Flags&net.FlagUp == 0 || i.Flags&net.FlagRunning == 0 {
			continue
		}
		addrs, err := InterfaceAddrs(i)
		if err != nil {
			continue
		}
		for _, a := range addrs {
			if ipn, ok := a.(*net.IPNet); ok && ipn.IP.To4() != nil {
				return true, nil
			}
		}
	}
	return false, nil
}

// Interfaces lists the host's network interfaces and InterfaceAddrs an
// interface's addresses; tests override both.
var (
	Interfaces     = net.Interfaces
	InterfaceAddrs = func(i net.Interface) ([]net.Addr, error) { return i.Addrs() }
)

// Supported NR bands, from the modem's own EPBSEH test reply.
func (d Device) supportedNR() []int {
	out, err := d.call(20*time.Second, "hybrid-supported")
	if err != nil {
		return nil
	}
	h, err := mtkphy.ParseEPBSEH("+EPBSEH: " + out)
	if err != nil {
		return nil
	}
	return h.NRSABands
}

// Supported LTE bands, from the modem's own EPBSE test reply.
func (d Device) supportedLTE() []int {
	out, err := d.call(20*time.Second, "bands-supported")
	if err != nil {
		return nil
	}
	b, err := mtkphy.ParseEPBSE("+EPBSE: " + out)
	if err != nil {
		return nil
	}
	return b.LTEBands
}

// Plan turns a page's request into an operation. It reads nothing itself, apart from
// the supported band list for a band change.
func (d Device) Plan(kind string, data map[string]any, state control.State) (control.Operation, error) {
	switch kind {
	case "cells":
		return d.cells(data, state)
	case "config":
		return d.config(data, state)
	case mtkendc.Kind:
		if _, ok := data["lte_check"].(bool); !ok {
			return control.Operation{}, notEnabled
		}
		return mtkendc.Plan(data)
	case scanName:
		return scanPlan(data)
	case cellListKind:
		return d.cellListPlan(data, state)
	}
	if wlKinds[kind] {
		return wlPlan(kind, data, d.supportedLTE())
	}
	return control.Operation{}, control.Refusal{Code: "unsupported_change", Message: "This change is not available."}
}

// cells sets the modem's one cell lock, or clears it. A new lock replaces any other.
// The modem stores the request; the readback is the request, so a lock is reported as
// acknowledged rather than proven in force.
func (d Device) cells(data map[string]any, state control.State) (control.Operation, error) {
	if !enabled()[ChangeCells] {
		return control.Operation{}, notEnabled
	}
	current, known := state[keyLock]
	if !known {
		return control.Operation{}, control.Refusal{Code: "backend_unavailable", Message: "The modem's cell lock could not be read."}
	}
	op := control.Operation{Kind: "cells", Disrupts: true, PreserveOnDisconnect: true, Unproven: control.Acknowledge, Polls: 6, Interval: time.Second, Settle: 90 * time.Second}
	if clear, _ := data["clear"].(bool); clear {
		// A slot's own Clear removes the lock only when that slot holds it.
		if current == "0" || (control.Field(data, "slot") != "" && slotAct(control.Field(data, "slot")) != strings.SplitN(current, ",", 2)[0]) {
			return op, nil
		}
		op.Changes = []contract.Change{{Key: keyLock, From: current, To: "0"}}
		op.Summary = []string{"Remove the cell lock. Bands and mode are unchanged."}
		return op, nil
	}
	act, label, maxPCI := slotAct(control.Field(data, "slot")), "4G LTE", 503
	switch act {
	case "11":
		label, maxPCI = "5G", 1007
	case "":
		return op, control.Invalid("Choose a lock.")
	}
	pci, err := control.Number(control.Field(data, "pci"), "PCI", 0, maxPCI)
	if err != nil {
		return op, err
	}
	channel, err := control.Number(control.Field(data, "channel"), "Channel", 0, 2279165)
	if err != nil {
		return op, err
	}
	to := act + "," + channel + "," + pci
	op.Changes = []contract.Change{{Key: keyLock, From: current, To: to}}
	op.Summary = []string{"Lock " + label + " to channel " + channel + ", PCI " + pci + ". This replaces any other cell lock."}
	if current == to {
		op.Summary[0] += " (sent again)"
	}
	return op, nil
}

// slotAct maps a page's lock slot to the modem's network type: 7 LTE, 11 NR (the one
// NR lock serves SA and NSA).
func slotAct(slot string) string {
	switch slot {
	case "lte":
		return "7"
	case "nr_sa", "nr_nsa", "nr":
		return "11"
	}
	return ""
}

// config covers mode and LTE and NR bands. Bands go first so that a new mode attaches with the
// new list. Reapply names settings to send even though they match.
func (d Device) config(data map[string]any, state control.State) (control.Operation, error) {
	on := enabled()
	op := control.Operation{Kind: "config", Disrupts: true, Unproven: control.Restore, Polls: 8, Interval: time.Second, Settle: 90 * time.Second}
	again := func(key string) bool {
		list, _ := data["reapply"].([]any)
		return slices.Contains(list, any(key))
	}
	for _, g := range []struct {
		data, key, label, prefix string
		supported                func() []int
	}{
		{"lte", keyLTE, "4G LTE bands", "B", d.supportedLTE},
		{"nr", keyNR, "5G NR bands", "n", d.supportedNR},
	} {
		raw, given := data[g.data]
		if !given {
			continue
		}
		if !on[ChangeBands] {
			return op, notEnabled
		}
		current, known := state[g.key]
		if !known {
			return op, control.Refusal{Code: "backend_unavailable", Message: "The modem's " + g.label + " could not be read."}
		}
		list, ok := raw.([]any)
		if !ok || len(list) == 0 {
			return op, control.Invalid("%s must keep at least one band.", g.label)
		}
		supported := g.supported()
		allowed := numbers(current)
		bands := []int{}
		for _, v := range list {
			n, ok := v.(float64)
			band := int(n)
			if !ok || n != float64(band) || (!slices.Contains(supported, band) && !slices.Contains(allowed, band)) {
				return op, control.Invalid("%s: %v is not a supported band.", g.label, v)
			}
			if !slices.Contains(bands, band) {
				bands = append(bands, band)
			}
		}
		slices.Sort(bands)
		if to := join(bands); to != current || again(g.key) {
			op.Changes = append(op.Changes, contract.Change{Key: g.key, From: current, To: to})
			op.Summary = append(op.Summary, g.label+": "+g.prefix+strings.ReplaceAll(current, ",", ", "+g.prefix)+" → "+g.prefix+strings.ReplaceAll(to, ",", ", "+g.prefix))
		}
	}
	if mode := control.Field(data, "mode"); mode != "" {
		if !on[ChangeMode] {
			return op, notEnabled
		}
		number, known := modeNumbers[mode]
		if !known {
			return op, control.Invalid("%q is not a radio mode.", mode)
		}
		current, readable := state[keyMode]
		if !readable {
			return op, control.Refusal{Code: "backend_unavailable", Message: "The modem's radio mode could not be read."}
		}
		if number != current || again(keyMode) {
			op.Changes = append(op.Changes, contract.Change{Key: keyMode, From: current, To: number})
			op.Summary = append(op.Summary, "Radio mode: "+modeLabel(modeID(current))+" → "+modeLabel(mode))
		}
	}
	return op, nil
}

// Config is the get_config reply.
func (d Device) Config(state control.State, canRestore bool) contract.Config {
	on := enabled()
	mode := contract.Mode{Current: modeID(state[keyMode]), Supported: Modes, Writable: on[ChangeMode]}
	lte := contract.BandGroup{ID: "lte", Label: "4G LTE bands", Prefix: "B", Supported: d.supportedLTE(),
		Allowed: numbers(state[keyLTE]), Readable: state[keyLTE] != "", Writable: on[ChangeBands]}
	if lte.Supported == nil {
		lte.Supported = []int{}
	}
	groups := []contract.BandGroup{lte}
	if nr, known := state[keyNR]; known {
		g := contract.BandGroup{ID: "nr", Label: "5G NR bands", Prefix: "N", Supported: d.supportedNR(),
			Allowed: numbers(nr), Readable: true, Writable: on[ChangeBands]}
		if g.Supported == nil {
			g.Supported = []int{}
		}
		groups = append(groups, g)
	}
	return contract.Config{Mode: mode, Bands: contract.Bands{Groups: groups},
		WriteEnabled: on[ChangeMode] || on[ChangeBands], CanRestore: canRestore && (on[ChangeMode] || on[ChangeBands])}
}

// Locks is the get_locks reply: one slot per network type, of which the modem holds at
// most one at a time.
func (d Device) Locks(state control.State) contract.Locks {
	writable := enabled()[ChangeCells]
	lock, readable := state[keyLock]
	slot := func(id, label, rat, act string) contract.LockSlot {
		s := contract.LockSlot{ID: id, Label: label, RAT: rat, Readable: readable, Writable: writable, State: contract.LockUnknown}
		if !readable {
			return s
		}
		s.State = contract.LockNone
		f := strings.Split(lock, ",")
		if len(f) == 3 && f[0] == act {
			ch, _ := strconv.Atoi(f[1])
			pci, _ := strconv.Atoi(f[2])
			s.State, s.Requested = contract.LockReported, &contract.Lock{Channel: ch, PCI: pci}
		}
		return s
	}
	return contract.Locks{Slots: []contract.LockSlot{slot("lte", "4G LTE cell", "lte", "7"), slot("nr_sa", "5G cell", "nr", "11")}}
}
