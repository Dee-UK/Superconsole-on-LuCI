package read

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"testing"

	"modemctl/contract"
)

func controls() *fake {
	f := live()
	f.netinfo["net_select"] = "WL_AND_5G"
	f.at["AT+EPBSE?"] = "+EPBSE: 16,129,2282225861,160,0,0,0,0,0,0\r\nOK\r\n"
	f.at["AT+EPBSEH?"] = `+EPBSEH: "00000010","00000081","880800C5000000A0","080000050000000000002000"` + "\r\nOK\r\n"
	return f
}

func group(t *testing.T, c contract.Config, id string) contract.BandGroup {
	t.Helper()
	for _, g := range c.Bands.Groups {
		if g.ID == id {
			return g
		}
	}
	t.Fatalf("no group %s", id)
	return contract.BandGroup{}
}

func TestConfigReportsEveryBandGroupReadOnly(t *testing.T) {
	c, err := Config(controls())
	if err != nil {
		t.Fatal(err)
	}
	if len(c.Bands.Groups) != 3 || c.WriteEnabled || c.Mode.Current != "WL_AND_5G" || len(c.Mode.Supported) != 5 {
		t.Fatalf("%+v", c)
	}
	lte := group(t, c, "lte")
	if got := lte.Allowed; len(got) != 9 || got[0] != 1 || got[len(got)-1] != 40 {
		t.Fatalf("LTE: %v", got)
	}
	for _, g := range c.Bands.Groups {
		if !g.Readable || g.Writable {
			t.Fatalf("%+v", g)
		}
	}
	if len(group(t, c, "nr_sa").Allowed) == 0 || len(group(t, c, "nr_nsa").Allowed) == 0 {
		t.Fatalf("%+v", c.Bands)
	}
}

func TestConfigFailsRatherThanGuessing(t *testing.T) {
	f := controls()
	delete(f.at, "AT+EPBSEH?")
	if _, err := Config(f); err == nil {
		t.Fatal("a partial band read must not look complete")
	}
}

func lockState(t *testing.T, f *fake, id string) contract.LockSlot {
	t.Helper()
	l, err := Locks(f)
	if err != nil {
		t.Fatal(err)
	}
	if err := l.Validate(); err != nil {
		t.Fatal(err)
	}
	for _, s := range l.Slots {
		if s.ID == id {
			return s
		}
	}
	t.Fatalf("no slot %s", id)
	return contract.LockSlot{}
}

func TestLockStatesNeverClaimMoreThanTheirEvidence(t *testing.T) {
	for _, tc := range []struct {
		name, tuple, want string
	}{
		{"no lock", "0,0", contract.LockNone},
		{"missing", "", contract.LockUnknown},
		{"malformed", "1,x", contract.LockUnknown},
		{"out of range", "999,200", contract.LockUnknown},
		{"matches serving", "100,200", contract.LockServingMatches},
		{"differs from serving", "101,200", contract.LockServingDiffers},
	} {
		f := live()
		f.netinfo["lock_lte_cell"] = tc.tuple
		f.netinfo["lock_nr_cell"] = "0,0,0"
		if s := lockState(t, f, "lte"); s.State != tc.want {
			t.Fatalf("%s: %q", tc.name, s.State)
		}
	}
}

func TestLockWithNoServingCellOfThatRATIsOnlyReported(t *testing.T) {
	f := live()
	f.netinfo["lock_nr_cell"] = "200,640000,78"
	s := lockState(t, f, "nr_nsa")
	if s.State != contract.LockReported || s.Requested.Band != "N78" {
		t.Fatalf("%+v", s)
	}
	f.netinfo["lock_nr_cell"] = "200,640000,0"
	if s = lockState(t, f, "nr_nsa"); s.State != contract.LockUnknown {
		t.Fatalf("an NR lock with no band: %+v", s)
	}
}

func TestStandaloneLockIsAlwaysUnverifiable(t *testing.T) {
	if s := lockState(t, live(), "nr_sa"); s.State != contract.LockUnverifiable || s.Readable || s.Requested != nil {
		t.Fatalf("%+v", s)
	}
}

func TestNeighbours(t *testing.T) {
	f := live()
	f.netinfo["lte_neighbor_cell"] = "100,200;110,1300;bad;"
	f.netinfo["nr5g_action_band"], f.netinfo["nr_neighbor_cell"] = "n78", "300,640000;301,7000;"
	n, err := Neighbours(f)
	if err != nil {
		t.Fatal(err)
	}
	if len(n.Cells) != 4 || !n.Cells[0].Serving || n.Cells[1].Serving || n.Cells[1].Band != "B3" {
		t.Fatalf("%+v", n.Cells)
	}
	if n.Cells[2].Band != "N78" || n.Cells[3].Band != "" {
		t.Fatalf("NR band is reused only inside its range: %+v", n.Cells[2:])
	}
}

func whitelist() *fake {
	f := live()
	f.at["AT+ECACOMB=0,0"] = "+ECACOMB: \"1A-3A;1A-7A\"\r\nOK\r\n"
	f.at["AT+ESBP?"] = "+ESBP: 0,11,\"AA\"\r\nOK\r\n"
	f.at[`AT+ESBP=7,"SBP_CONFIG_CA_COMB_BY_SBPID"`] = "+ESBP: 1\r\nOK\r\n"
	f.at["AT+ECASW?"] = "+ECASW: 1\r\nOK\r\n"
	return f
}

func TestWhitelist(t *testing.T) {
	w, err := Whitelist(whitelist())
	if err != nil {
		t.Fatal(err)
	}
	if w.RunningCombos != 2 || *w.ActiveSBPID != 11 || w.Operator != "Three UK" || w.Feature909 != "on" || !*w.CASwitch {
		t.Fatalf("%+v", w)
	}
}

func TestWhitelistExtrasAreOptional(t *testing.T) {
	f := whitelist()
	delete(f.at, "AT+ESBP?")
	delete(f.at, `AT+ESBP=7,"SBP_CONFIG_CA_COMB_BY_SBPID"`)
	w, err := Whitelist(f)
	if err != nil || w.RunningCombos != 2 || w.ActiveSBPID != nil || w.Feature909 != "unknown" {
		t.Fatalf("%+v, %v", w, err)
	}
	delete(f.at, "AT+ECACOMB=0,0")
	if _, err = Whitelist(f); err == nil {
		t.Fatal("the running list is the point of this read")
	}
}

func TestAntenna(t *testing.T) {
	f := live()
	f.calls = map[string]map[string]any{"uci.get": {"values": map[string]any{"as_mode": "front_directional"}}}
	a, err := Antenna(f)
	if err != nil || a.Mode != "directional" {
		t.Fatalf("%+v, %v", a, err)
	}
	f.calls["uci.get"] = map[string]any{"values": map[string]any{}}
	if _, err = Antenna(f); err == nil {
		t.Fatal("no value must not look like a mode")
	}
}

func TestAntennaCarriesRawSwitchPositions(t *testing.T) {
	f := live()
	f.calls = map[string]map[string]any{"uci.get": {"values": map[string]any{"as_mode": "auto", "auto_ant_state": "x"}}, "zwrt_bsp.ant.get": {"antenna_state": float64(3)}}
	a, err := Antenna(f)
	if err != nil || a.Mode != "auto" || a.Using != "" || len(a.Switches) != 4 || a.Switches[0] != 3 {
		t.Fatalf("%+v %v", a, err)
	}
	delete(f.calls, "zwrt_bsp.ant.get")
	if a, err := Antenna(f); err != nil || len(a.Switches) != 0 {
		t.Fatalf("%+v %v", a, err)
	}
}

func TestSwitchPositionsNameTheAntenna(t *testing.T) {
	for positions, want := range map[string]string{"3 3 4 4": "directional", "2 2 4 4": "wide", "1 1 1 1": "omni", "1 2 3 4": ""} {
		s := fmt.Sprintf("[%s]", positions)
		if got := antennaPatterns[s]; got != want {
			t.Fatalf("%s: %q", s, got)
		}
	}
	f := live()
	f.calls = map[string]map[string]any{"uci.get": {"values": map[string]any{"as_mode": "auto"}}, "zwrt_bsp.ant.get": {"antenna_state": float64(3)}}
	if a, _ := Antenna(f); a.Selected != "" {
		t.Fatalf("an unseen pattern was named: %+v", a)
	}
}

func TestDiagnosticsSurvivesFailedParts(t *testing.T) {
	dir := t.TempDir()
	release, events := filepath.Join(dir, "release"), filepath.Join(dir, "events.log")
	os.WriteFile(release, []byte("sc25-0.0.0-1-abc\n"), 0o644)
	os.WriteFile(events, []byte("one\ntwo\nthree\n"), 0o644)
	f := live()
	f.identity = `AT response:MTK2\r\nMOLY.NR16.R2.MD800.MP.V52.P38\r\nOK\r\n`
	f.at["AT+EGREG?"] = "+EGREG: 3,1,\"1\",\"2\",8192,\"00\",0,0,0,1,0,0,0\r\nOK\r\n"
	f.calls = map[string]map[string]any{"uci.get": {"values": map[string]any{"as_mode": "omni"}}}
	d := Diagnostics(f, release, events, 2)
	if d.ModemFirmware != "MOLY.NR16.R2.MD800.MP.V52.P38" || d.Release != "sc25-0.0.0-1-abc" || len(d.Events) != 2 || d.Events[1] != "three" {
		t.Fatalf("%+v", d)
	}
	if *d.EnDC.Restricted || !*d.EnDC.Supported || *d.EnDC.Available {
		t.Fatalf("%+v", d.EnDC)
	}
	f.atErr = errors.New("busy")
	d = Diagnostics(f, release, filepath.Join(dir, "gone"), 2)
	if d.EnDC != nil || len(d.Warnings) != 2 || d.Release == "" {
		t.Fatalf("%+v", d)
	}
}

func TestShortRegistrationReportHasNoFlags(t *testing.T) {
	if parseEnDC("+EGREG: 2,1\r\nOK\r\n") != nil {
		t.Fatal("flags invented")
	}
}

func TestCapabilitiesOfferOnlyWhatIsEnabled(t *testing.T) {
	if c := Capabilities(live(), []string{}); len(c.Actions) != 0 || c.Actions == nil {
		t.Fatalf("%+v", c.Actions)
	}
	if c := Capabilities(live(), []string{"antenna"}); len(c.Actions) != 1 {
		t.Fatalf("%+v", c.Actions)
	}
	c := Capabilities(live(), []string{"scan", "cells", "cells_multi", "whitelist"})
	if len(c.Notices) != 0 || len(c.Actions) != 4 {
		t.Fatalf("%+v", c)
	}
}

func TestBasebandVersionIsObservedRatherThanFirmwareGated(t *testing.T) {
	for _, v := range []string{"MOLY.NR16.R2.MD800.MP.V52.P38", "MOLY.future.P99"} {
		for _, raw := range []string{v + "\r\nOK\r\n", v + `\r\nOK\r\n`} {
			if basebandVersion(raw) != v {
				t.Fatal(raw)
			}
		}
	}
	for _, raw := range []string{"ZTE\nBD_EXAMPLE\nOK", "MOLY.P38", "MOLY.\nOK", "MOLY.P38\nERROR\nOK", "MOLY.P38\nMOLY.P39\nOK", "MOLY.<script>\nOK"} {
		if basebandVersion(raw) != "" {
			t.Fatal(raw)
		}
	}
}

// A real provider call per switch, with external Auto transitions between samples.
type antennaSequence struct {
	*fake
	samples [][]int
	calls   int
	failAt  int
}

func (f *antennaSequence) Call(object, method string, args ...string) (map[string]any, error) {
	if object != "zwrt_bsp.ant" || method != "get" {
		return f.fake.Call(object, method, args...)
	}
	f.calls++
	if f.calls == f.failAt {
		return nil, errors.New("switch observation failed")
	}
	sample := (f.calls - 1) / 4
	if sample >= len(f.samples) {
		sample = len(f.samples) - 1
	}
	return map[string]any{"antenna_state": float64(f.samples[sample][(f.calls-1)%4])}, nil
}
func TestAutoAntennaRequiresCurrentCompleteStableSwitchSamples(t *testing.T) {
	base := live()
	base.calls = map[string]map[string]any{"uci.get": {"values": map[string]any{"as_mode": "auto", "auto_ant_state": "old manual direction"}}}
	for _, tc := range []struct {
		name     string
		samples  [][]int
		fail     int
		selected string
	}{
		{"stable directional", [][]int{{3, 3, 4, 4}, {3, 3, 4, 4}}, 0, "directional"},
		{"unmatched state five", [][]int{{5, 5, 1, 1}, {5, 5, 1, 1}}, 0, ""},
		{"transition to known pattern", [][]int{{3, 3, 4, 4}, {1, 1, 1, 1}}, 0, ""},
		{"second sample failed", [][]int{{3, 3, 4, 4}, {3, 3, 4, 4}}, 6, ""},
	} {
		t.Run(tc.name, func(t *testing.T) {
			f := &antennaSequence{fake: base, samples: tc.samples, failAt: tc.fail}
			a, err := Antenna(f)
			if err != nil || a.Selected != tc.selected || a.Using != "" || a.Mode != "auto" || a.ObservedAt == 0 {
				t.Fatalf("%+v: %v", a, err)
			}
			if len(base.sent) != 0 {
				t.Fatal("antenna observation issued AT command")
			}
		})
	}
}
