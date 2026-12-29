//go:build !simmodem

package zte

import (
	"os"
	"path/filepath"
	"time"

	"modemctl/control"
	"modemctl/mc7510/celllist"
	"modemctl/mc7510/modem"
	"modemctl/mc7510/whitelist"
	"modemctl/mc7510/write"
	"modemctl/mipc/scan"
	"modemctl/providers/mtkendc"
)

const (
	dataDir     = control.RuntimeDir
	journalKept = 32
	scanHelper  = "/opt/sc-engine/sc-scan-native"
	lockHelper  = "/opt/sc-engine/sc-cell-lock"
	unconfirmed = "/tmp/modemctl-native-scan-unconfirmed"
	vendorDir   = "/mnt/vendor"
)

// production wires the real modem. Nothing is enabled until the enabled file names it.
func production(m modem.Writer, data, helper, proc, vendor string) (*control.Engine, write.Device, *scan.Runner, *whitelist.Store) {
	runner := &scan.Runner{Helper: helper, Dir: filepath.Join(data, "scan"), Proc: proc, Marker: unconfirmed}
	store := &whitelist.Store{M: m, Root: vendor, Dir: filepath.Join(data, "whitelist")}
	d := write.Device{M: m, Enabled: filepath.Join(data, "writes-enabled"), CellularDir: "/opt/sc-host/site/cellular", Scans: runner, WAN: nativeWAN(m)}
	lockLists = &celllist.Runner{M: m, Helper: lockHelper, Dir: filepath.Join(data, "celllist"), Connected: d.Connected, Settle: 90 * time.Second, Poll: 2 * time.Second}
	return &control.Engine{Store: control.Store{Dir: filepath.Join(data, "journal"), Keep: journalKept}, Device: d, Plans: d.Plan, Spawn: spawn, Tick: time.Second,
		Workers: map[string]control.Worker{mtkendc.Kind: d.EnforceENDC, "cell_list": lockLists.Work, "scan": runner.Work, "wl_build": store.Build, "wl_clear_build": store.BuildClear, "wl_preview": store.Preview, "wl_deploy": store.Deploy}}, d, runner, store
}

// nativeWAN is netifd's cellular WAN, the native release's authoritative state.
func nativeWAN(m modem.Writer) func() (bool, error) {
	if l, ok := m.(*modem.Local); ok {
		return func() (bool, error) { return l.NativeInterfaceUp("wan") }
	}
	return nil
}

// open is the release's route to the modem, for root only.
func open() (modem.Modem, bool) {
	m := modem.New()
	engine, device, scans, lists = production(m, dataDir, scanHelper, "/proc", vendorDir)
	return m, os.Geteuid() == 0
}
