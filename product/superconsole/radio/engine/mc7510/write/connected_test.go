package write

import (
	"errors"
	"testing"

	"modemctl/mc7510/sim"
)

// On the native release ZTE's network.interface no longer reflects the WAN; netifd in the
// view owns it. A registered modem with an up native WAN is connected even when the
// vendor interface reads down, so a cell list or band change is not wrongly rolled back.
func TestConnectedReadsNativeWAN(t *testing.T) {
	dir := t.TempDir()
	f := sim.Firmware{Mode: "WL_AND_5G", Bearer: "LTE", LTE: []int{1, 3, 7}, LockLTE: "0,0", LockNR: "0,0,0", PCI: 100, EARFCN: 1300, WANDown: true}
	if err := sim.CreateFirmware(dir, f); err != nil {
		t.Fatal(err)
	}
	wan := true
	d := Device{M: sim.ZTE{Dir: dir}, WAN: func() (bool, error) { return wan, nil }}
	if up, err := d.Connected(); err != nil || !up {
		t.Fatalf("native WAN up: got %v, %v", up, err)
	}
	wan = false
	if up, _ := d.Connected(); up {
		t.Fatal("native WAN down must not count as connected")
	}
	d.WAN = func() (bool, error) { return false, errors.New("netifd unavailable") }
	if up, err := d.Connected(); up || err == nil {
		t.Fatal("a failed native read must not count as connected")
	}
	if err := sim.UpdateFirmware(dir, func(f *sim.Firmware) { f.Down = true }); err != nil {
		t.Fatal(err)
	}
	d.WAN = func() (bool, error) { return true, nil }
	if up, _ := d.Connected(); up {
		t.Fatal("an unregistered modem is not connected")
	}
}
