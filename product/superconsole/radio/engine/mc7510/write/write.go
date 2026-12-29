// Package write is the MC7510's side of the control path: what its settings are, how
// each is changed, and what each type of change is allowed to do. It holds the rules
// learned from the modem, and every one of them has a reason in
// docs/reference/mc7510/PROTOCOL-RECORD.md.
//
// A type of change exists on a modem only once it is named in the enabled file, one
// per line. That file is the gate: each type is enabled after its own live test, and
// removing the line turns it off again at once, with no restart.
package write

import (
	"errors"
	"fmt"
	"os"
	"sort"
	"strconv"
	"strings"

	"modemctl/contract"
	"modemctl/control"
	"modemctl/mc7510/cellular"
	"modemctl/mc7510/modem"
	"modemctl/mc7510/read"
	"modemctl/mtkphy"
	"modemctl/providers/mtkendc"
)

// Types of change, each enabled separately.
const (
	Mode       = "mode"
	Bands      = "bands"
	Cells      = "cells"
	Antenna    = "antenna"
	Reboot     = "reboot"
	ATWrite    = "at_write"
	CellsMulti = "cells_multi"
	Scan       = "scan"
	Whitelist  = "whitelist"
	APN        = "cellular_apn"
	Roaming    = "roaming"
)

// Settings. "nr" holds the SA and NSA lists together, as SA/NSA, because they have one
// write order and can share one write. "boot" is the kernel's boot ID.
const (
	keyMode    = "mode"
	keyLTE     = "lte"
	keyNR      = "nr"
	keyAntenna = "antenna"
	keyLockLTE = "lock_lte"
	keyLockNSA = "lock_nsa"
	keyLockSA  = "lock_sa"
	keyBoot    = "boot"
)

const (
	netinfoObject = "zte_nwinfo_api"
	wanInterface  = "zte_wan"
	bootFile      = "/proc/sys/kernel/random/boot_id"
	noLTELock     = "0,0"
	noNRLock      = "0,0,0"
)

// Device is one MC7510.
type Device struct {
	M           modem.Writer
	Enabled     string // the enabled file
	Boot        string // the boot ID file; empty means the kernel's
	CellularDir string // native private profile/policy store
	Scans       ScanChecks
	// WAN reads the authoritative WAN state. The native release sets it to netifd's
	// interface; without it the vendor interface is read (the simulator).
	WAN func() (bool, error)
}

// ScanChecks is what a scan needs from its runner before it can be planned.
type ScanChecks interface{ Check() error }

// enabled reads the gate. A missing file enables nothing.
func (d Device) enabled() map[string]bool {
	on := map[string]bool{}
	raw, err := os.ReadFile(d.Enabled)
	if err != nil {
		return on
	}
	for _, line := range strings.Split(string(raw), "\n") {
		on[strings.TrimSpace(line)] = true
	}
	return on
}

// Allowed says whether a type of change is enabled.
func (d Device) Allowed(kind string) bool { return d.enabled()[kind] }

// EnforceENDC rechecks permission in the detached worker before using ATCI.
func (d Device) EnforceENDC(t control.Task) contract.Outcome {
	if !d.Allowed(Whitelist) {
		return contract.Outcome{Result: contract.ResultFailed, Detail: "Whitelist writes are disabled."}
	}
	return mtkendc.Exchange(d.M.Raw).Apply(t.Data)
}

// Actions is what the capabilities offer the pages.
func (d Device) Actions() []string {
	on := d.enabled()
	actions := []string{}
	if on[Mode] || on[Bands] {
		actions = append(actions, "config")
	}
	for _, kind := range []string{Mode, Bands, Cells, CellsMulti, Antenna, Reboot, ATWrite, Scan, Whitelist, APN, Roaming} {
		if on[kind] {
			actions = append(actions, kind)
		}
	}
	return actions
}

// Annotate marks what the pages may offer on the configuration they read.
func (d Device) Annotate(c *contract.Config) {
	on := d.enabled()
	c.Mode.Writable = on[Mode]
	c.WriteEnabled = on[Mode] || on[Bands]
	for i := range c.Bands.Groups {
		c.Bands.Groups[i].Writable = on[Bands]
	}
}

// AnnotateLocks marks the slots that can be changed.
func (d Device) AnnotateLocks(l *contract.Locks) {
	on := d.enabled()[Cells]
	for i := range l.Slots {
		l.Slots[i].Writable = on
	}
}

func join(bands []int) string {
	sorted := append([]int{}, bands...)
	sort.Ints(sorted)
	parts := make([]string, len(sorted))
	for i, b := range sorted {
		parts[i] = strconv.Itoa(b)
	}
	return strings.Join(parts, ",")
}

// modeOf is the reported selection. Firmware can leave the bearer behind after a
// change to LTE only, so that does not count as done until the bearer follows.
func modeOf(n map[string]any) string {
	mode := read.Text(n, "net_select")
	bearer := strings.ToUpper(strings.TrimSpace(read.Text(n, "network_type")))
	switch bearer {
	case "ENDC", "LTE-NSA", "LTE_NSA", "NSA", "SA", "NR5G-SA", "NR5G_SA":
		if mode == "Only_LTE" {
			return mode + " (bearer " + bearer + ")"
		}
	}
	return mode
}

// tuple keeps a lock tuple only if it is well formed. Anything else is unknown, which
// is never evidence of no lock, so it stays out of the state.
func tuple(raw string, fields int) (string, bool) {
	parts := strings.Split(raw, ",")
	if len(parts) != fields {
		return "", false
	}
	for i, p := range parts {
		p = strings.TrimSpace(p)
		if _, err := strconv.Atoi(p); err != nil {
			return "", false
		}
		parts[i] = p
	}
	return strings.Join(parts, ","), true
}

// Read returns every setting that has a readback. SA cell locks have none, so they
// are left out. Bands come from the modem itself, because ZTE's displays omit hidden
// bands.
func (d Device) Read() (control.State, error) {
	n, err := d.M.Call(netinfoObject, "nwinfo_get_netinfo")
	if err != nil {
		return nil, err
	}
	raw, err := d.M.Read("AT+EPBSE?")
	if err != nil {
		return nil, err
	}
	lte, err := mtkphy.ParseEPBSE(raw)
	if err != nil {
		return nil, err
	}
	if raw, err = d.M.Read("AT+EPBSEH?"); err != nil {
		return nil, err
	}
	nr, err := mtkphy.ParseEPBSEH(raw)
	if err != nil {
		return nil, err
	}
	state := control.State{keyMode: modeOf(n), keyLTE: join(lte.LTEBands), keyNR: join(nr.NRSABands) + "/" + join(nr.NRNSABands)}
	if a, err := read.Antenna(d.M); err == nil {
		state[keyAntenna] = a.Mode
	}
	if v, ok := tuple(read.Text(n, "lock_lte_cell"), 2); ok {
		state[keyLockLTE] = v
	}
	if v, ok := tuple(read.Text(n, "lock_nr_cell"), 3); ok {
		state[keyLockNSA] = v
	}
	path := d.Boot
	if path == "" {
		path = bootFile
	}
	if id, err := os.ReadFile(path); err == nil {
		state[keyBoot] = strings.TrimSpace(string(id))
	}
	if d.CellularDir != "" && (d.enabled()[APN] || d.enabled()[Roaming]) {
		if extra, err := (cellular.Device{M: d.M, Dir: d.CellularDir}).State(); err == nil {
			for k, v := range extra {
				state[k] = v
			}
		}
	}
	return state, nil
}

func args(pairs ...string) string {
	var b strings.Builder
	b.WriteString("{")
	for i := 0; i+1 < len(pairs); i += 2 {
		if i > 0 {
			b.WriteString(",")
		}
		fmt.Fprintf(&b, "%q:%q", pairs[i], pairs[i+1])
	}
	b.WriteString("}")
	return b.String()
}

// definite turns the modem's rejection into the framework's. Anything else keeps its
// meaning: the effect is unknown.
func definite(err error) error {
	if errors.Is(err, modem.ErrRejected) {
		return fmt.Errorf("%w: %v", control.ErrRefused, err)
	}
	return err
}

func unsent(err error) error { return fmt.Errorf("%w: nothing sent: %v", control.ErrRefused, err) }

func (d Device) nwinfo(method string, pairs ...string) error {
	return definite(d.M.Change(netinfoObject, method, args(pairs...)))
}

// Write sends one setting. A write that needs a fresh read first refuses if that read
// fails, because nothing has been sent.
func (d Device) Write(key, value string) error {
	switch key {
	case cellular.APNKey, cellular.RoamingKey:
		return (cellular.Device{M: d.M, Dir: d.CellularDir}).Write(key, value)
	case keyMode:
		return d.nwinfo("nwinfo_set_netselect", "net_select", value)
	case keyLTE:
		return d.writeLTE(value)
	case keyNR:
		return d.writeNR(value)
	case keyAntenna:
		router, ok := routerModes[value]
		if !ok {
			return fmt.Errorf("%w: antenna mode %q", control.ErrRefused, value)
		}
		return d.nwinfo("nwinfo_set_odu_as_mode", "odu_as_mode", router)
	case keyLockLTE:
		f := strings.Split(value, ",")
		if len(f) == 2 {
			return d.nwinfo("nwinfo_lock_lte_cell", "lock_lte_pci", f[0], "lock_lte_earfcn", f[1])
		}
	case keyLockNSA:
		f := strings.Split(value, ",")
		if len(f) == 3 {
			return d.nwinfo("nwinfo_lock_nr_cell", "lock_nr_pci", f[0], "lock_nr_earfcn", f[1], "lock_nr_cell_band", f[2])
		}
	case keyLockSA:
		f := strings.Split(value, ",")
		if len(f) == 3 {
			return d.nwinfo("nwinfo_set_sa_celllock", "PCI", f[0], "Arfcn", f[1], "SCS", f[2])
		}
	case keyBoot:
		// Only a request for a restart, never a restore of an old boot ID.
		if value == "" {
			// General system shutdown belongs to the OW25 procd system service.
			// Keep the existing explicit-apply job contract; never fall back to vendor policy.
			return definite(d.M.Change("system", "reboot", "{}"))
		}
	}
	return fmt.Errorf("%w: cannot write %s=%s", control.ErrRefused, key, value)
}

func (d Device) writeLTE(value string) error {
	bands, err := numbers(value)
	if err != nil {
		return fmt.Errorf("%w: %v", control.ErrRefused, err)
	}
	raw, err := d.M.Read("AT+EPBSE?")
	if err != nil {
		return unsent(err)
	}
	current, err := mtkphy.ParseEPBSE(raw)
	if err != nil {
		return unsent(err)
	}
	command, err := mtkphy.EPBSECommand(current, bands)
	if err != nil {
		return fmt.Errorf("%w: %v", control.ErrRefused, err)
	}
	return definite(d.M.SetLTEBands(command))
}

// writeNR keeps the firmware's rules in one place: type 0 restores NSA afterwards, so
// SA always goes first, and two lists that are the same collapse to one type 2 write.
// An unchanged pair is sent again as it stands, for an idempotent test.
func (d Device) writeNR(value string) error {
	sides := strings.Split(value, "/")
	if len(sides) != 2 || sides[0] == "" || sides[1] == "" {
		return fmt.Errorf("%w: NR bands %q", control.ErrRefused, value)
	}
	raw, err := d.M.Read("AT+EPBSEH?")
	if err != nil {
		return unsent(err)
	}
	current, err := mtkphy.ParseEPBSEH(raw)
	if err != nil {
		return unsent(err)
	}
	sa, nsa := sides[0] != join(current.NRSABands), sides[1] != join(current.NRNSABands)
	if !sa && !nsa {
		sa, nsa = true, true
	}
	send := func(kind, list string) error {
		return d.nwinfo("nwinfo_set_nrbandlock", "nr5g_band", list, "nr5g_type", kind)
	}
	if sa && nsa && sides[0] == sides[1] {
		return send("2", sides[0])
	}
	if sa {
		if err := send("0", sides[0]); err != nil {
			return err
		}
	}
	if nsa {
		return send("1", sides[1])
	}
	return nil
}

// Connected needs both the modem's registration and the WAN interface, because either
// can recover without the other. Registration stays a ZTE read; the WAN is netifd's.
func (d Device) Connected() (bool, error) {
	n, err := d.M.Call(netinfoObject, "nwinfo_get_netinfo")
	if err != nil {
		return false, err
	}
	if !read.Registered(n) {
		return false, nil
	}
	if d.WAN != nil {
		return d.WAN()
	}
	dump, err := d.M.Call("network.interface", "dump")
	if err != nil {
		return false, err
	}
	list, _ := dump["interface"].([]any)
	for _, item := range list {
		if i, ok := item.(map[string]any); ok && i["interface"] == wanInterface {
			up, _ := i["up"].(bool)
			return up, nil
		}
	}
	return false, nil
}

// Proves compares a lock with the serving cell, because ZTE stores the request either
// way: on 20 October a lock returned success and the modem stayed where it was.
func (d Device) Proves(c contract.Change) (bool, error) {
	if c.Key == cellular.APNKey || c.Key == cellular.RoamingKey {
		return (cellular.Device{M: d.M, Dir: d.CellularDir}).Proves(c)
	}
	if c.Key == keyAntenna {
		a, err := read.Antenna(d.M)
		if err != nil {
			return false, err
		}
		if c.To == "auto" {
			return a.Mode == "auto", nil
		}
		return a.Mode == c.To && a.Selected == c.To, nil
	}
	slot := map[string]string{keyLockLTE: "lte", keyLockNSA: "nr_nsa"}[c.Key]
	if slot == "" || c.To == noLTELock || c.To == noNRLock {
		return true, nil
	}
	locks, err := read.Locks(d.M)
	if err != nil {
		return false, err
	}
	for _, s := range locks.Slots {
		if s.ID == slot {
			return s.State == contract.LockServingMatches, nil
		}
	}
	return false, nil
}

// RawCommand is the Diagnostics slider's route, for the engine's Direct.
func (d Device) RawCommand(command string) (string, error) {
	text, err := d.M.Raw(command)
	return text, definite(err)
}
