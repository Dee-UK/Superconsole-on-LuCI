package read

import (
	"fmt"
	"os"
	"slices"
	"sort"
	"strconv"
	"strings"
	"time"

	"modemctl/contract"
	"modemctl/mc7510/modem"
	"modemctl/mtkphy"
)

// The bands this hardware supports, from the driver. The modem reports what is
// allowed, not what is possible.
var (
	LTEBands = []int{1, 2, 3, 5, 7, 8, 18, 19, 20, 26, 28, 32, 34, 38, 39, 40, 41, 42, 43, 48, 71}
	NRBands  = []int{1, 2, 3, 5, 7, 8, 18, 20, 26, 28, 34, 38, 39, 40, 41, 48, 71, 75, 76, 77, 78}
)

// Modes are the selections ZTE accepts.
var Modes = []contract.ModeOption{{ID: "WL_AND_5G", Label: "Automatic (5G/LTE/3G)"}, {ID: "4G_AND_5G", Label: "5G/LTE"},
	{ID: "Only_5G", Label: "5G SA only"}, {ID: "WCDMA_AND_LTE", Label: "LTE/3G"}, {ID: "Only_LTE", Label: "LTE only"}}

var operators = map[int]string{11: "Three UK", 15: "O2 UK"}

// Config reads the mode and all three band groups. Band masks come from the modem
// itself, because ZTE's stored displays can omit hidden bands.
func Config(m modem.Modem) (contract.Config, error) {
	var c contract.Config
	raw, err := m.Read("AT+EPBSE?")
	if err != nil {
		return c, err
	}
	lte, err := mtkphy.ParseEPBSE(raw)
	if err != nil {
		return c, err
	}
	if raw, err = m.Read("AT+EPBSEH?"); err != nil {
		return c, err
	}
	nr, err := mtkphy.ParseEPBSEH(raw)
	if err != nil {
		return c, err
	}
	n, err := m.Call("zte_nwinfo_api", "nwinfo_get_netinfo")
	if err != nil {
		return c, err
	}
	group := func(id, label, prefix string, supported, allowed []int) contract.BandGroup {
		return contract.BandGroup{ID: id, Label: label, Prefix: prefix, Supported: supported, Allowed: sorted(allowed), Readable: true}
	}
	c.Bands.Groups = []contract.BandGroup{group("lte", "4G LTE bands", "B", LTEBands, lte.LTEBands),
		group("nr_sa", "5G SA bands", "N", NRBands, nr.NRSABands), group("nr_nsa", "5G NSA bands", "N", NRBands, nr.NRNSABands)}
	c.Mode = contract.Mode{Current: text(n, "net_select"), Supported: Modes}
	return c, nil
}

func sorted(v []int) []int {
	out := append([]int{}, v...)
	sort.Ints(out)
	return out
}

// Locks reads the three independent slots and compares each with the serving cell.
func Locks(m modem.Modem) (contract.Locks, error) {
	n, err := m.Call("zte_nwinfo_api", "nwinfo_get_netinfo")
	if err != nil {
		return contract.Locks{}, err
	}
	s := fromNetinfo(n, 0)
	return contract.Locks{Slots: []contract.LockSlot{
		slot("lte", "4G LTE", "LTE", text(n, "lock_lte_cell"), s, false),
		slot("nr_nsa", "5G NSA", "NR", text(n, "lock_nr_cell"), s, true),
		{ID: "nr_sa", Label: "5G SA", RAT: "NR", NeedsSCS: true, State: contract.LockUnverifiable},
	}}, nil
}

// slot decodes a tuple. A missing or malformed one is unknown, never evidence of no
// lock. A reported lock is what ZTE stored, so it is compared with the serving cell
// and not taken as proof.
func slot(id, label, rat, raw string, s contract.Status, nr bool) contract.LockSlot {
	out := contract.LockSlot{ID: id, Label: label, RAT: rat, NeedsBand: nr, Readable: true, State: contract.LockUnknown}
	f := fields(raw)
	limits := []int{503, 262143}
	if nr {
		limits = []int{1007, 3279165, 1024}
	}
	if len(f) != len(limits) {
		return out
	}
	values := make([]int, len(f))
	zero := true
	for i := range f {
		n, err := strconv.Atoi(f[i])
		if err != nil || n < 0 || n > limits[i] {
			return out
		}
		values[i], zero = n, zero && n == 0
	}
	if zero {
		out.State = contract.LockNone
		return out
	}
	if nr && values[2] == 0 {
		return out
	}
	lock := contract.Lock{PCI: values[0], Channel: values[1]}
	if nr {
		lock.Band = "N" + strconv.Itoa(values[2])
	} else {
		lock.Band = lteBandFor(values[1])
	}
	out.Requested, out.State = &lock, contract.LockReported
	for _, cell := range s.Serving {
		if cell.RAT != rat {
			continue
		}
		out.State = contract.LockServingDiffers
		if cell.PCI != nil && cell.Channel != nil && *cell.PCI == lock.PCI && *cell.Channel == lock.Channel {
			out.State = contract.LockServingMatches
		}
	}
	return out
}

func lteBandFor(earfcn int) string {
	for _, r := range []struct{ lo, hi, band int }{{0, 599, 1}, {600, 1199, 2}, {1200, 1949, 3}, {2750, 3449, 7}, {3450, 3799, 8},
		{6150, 6449, 20}, {9210, 9659, 28}, {9920, 10359, 32}, {37750, 38249, 38}, {38650, 39649, 40}, {39650, 41589, 41},
		{41590, 43589, 42}, {43590, 45589, 43}} {
		if earfcn >= r.lo && earfcn <= r.hi {
			return "B" + strconv.Itoa(r.band)
		}
	}
	return ""
}

// Neighbours reads the listed cells. The tuple omits the NR band, and the serving
// band is reused only inside its own range, because N77 and N78 overlap.
func Neighbours(m modem.Modem) (contract.Neighbours, error) {
	n, err := m.Call("zte_nwinfo_api", "nwinfo_get_netinfo")
	if err != nil {
		return contract.Neighbours{Cells: []contract.Neighbour{}}, err
	}
	out := contract.Neighbours{Cells: []contract.Neighbour{}}
	for _, record := range records(text(n, "lte_neighbor_cell")) {
		f := fields(record)
		if len(f) < 2 {
			continue
		}
		c := contract.Neighbour{RAT: "LTE", PCI: integer(f[0]), Channel: integer(f[1]),
			Serving: f[1] == text(n, "wan_active_channel") && f[0] == text(n, "lte_pci")}
		if c.Channel != nil {
			c.Band = lteBandFor(*c.Channel)
		}
		out.Cells = append(out.Cells, c)
	}
	band := strings.TrimPrefix(strings.ToUpper(text(n, "nr5g_action_band")), "N")
	for _, record := range records(text(n, "nr_neighbor_cell")) {
		f := fields(record)
		if len(f) < 2 {
			continue
		}
		c := contract.Neighbour{RAT: "NR", PCI: integer(f[0]), Channel: integer(f[1]),
			Serving: f[1] == text(n, "nr5g_action_channel") && f[0] == text(n, "nr5g_pci")}
		if c.Channel != nil && nrFits(*c.Channel, band) {
			c.Band = "N" + band
		}
		out.Cells = append(out.Cells, c)
	}
	return out, nil
}

func nrFits(arfcn int, band string) bool {
	switch band {
	case "77":
		return arfcn >= 620000 && arfcn <= 680000
	case "78":
		return arfcn >= 620000 && arfcn <= 653333
	}
	return false
}

// Whitelist reads the running list. Package state needs the OPOTA store, which R6
// brings into the view, so this reports the modem's view only.
func Whitelist(m modem.Modem) (contract.Whitelist, error) {
	w := contract.Whitelist{Feature909: "unknown", Combos: []string{}}
	raw, err := m.Read("AT+ECACOMB=0,0")
	if err != nil {
		return w, err
	}
	if w.Combos, err = mtkphy.ParseECACOMB(raw); err != nil {
		w.Combos = []string{}
		return w, err
	}
	w.RunningCombos = len(w.Combos)
	if raw, err := m.Read("AT+ESBP?"); err == nil {
		if id, err := mtkphy.ParseESBPActive(raw); err == nil {
			w.ActiveSBPID, w.Operator = &id, operators[id]
		}
	}
	if raw, err := m.Read(`AT+ESBP=7,"SBP_CONFIG_CA_COMB_BY_SBPID"`); err == nil {
		if on, err := mtkphy.ParseESBPFlag(raw); err == nil {
			w.Feature909 = map[bool]string{true: "on", false: "off"}[on]
		}
	}
	if raw, err := m.Read("AT+ECASW?"); err == nil {
		if on, err := mtkphy.ParseECASW(raw); err == nil {
			w.CASwitch = &on
		}
	}
	return w, nil
}

// antennaSwitches are the switches the firmware sets on this hardware. The rest report
// nothing.
var antennaSwitches = []int{5, 6, 7, 8}

// antennaPatterns are the positions each fixed mode sets, read off this modem in each
// mode. Auto sets one of these, which is how it shows what it picked.
var antennaPatterns = map[string]string{"[3 3 4 4]": "directional", "[2 2 4 4]": "wide", "[1 1 1 1]": "omni"}

var antennaNames = map[string]string{"auto": "auto", "front_directional": "directional", "rear_directional": "wide", "omni": "omni"}

// Antenna reads the selection ZTE stores.
func Antenna(m modem.Modem) (contract.Antenna, error) {
	r, err := m.Call("uci", "get", `{"config":"zte_nwinfo","section":"odu_as_mode"}`)
	if err != nil {
		return contract.Antenna{}, err
	}
	values, _ := r["values"].(map[string]any)
	mode := firstOf(values, "odu_as_mode", "mode", "as_mode")
	if mode == "" {
		return contract.Antenna{}, fmt.Errorf("no antenna mode reported")
	}
	if name, ok := antennaNames[strings.ToLower(mode)]; ok {
		mode = name
	}
	// The stored auto_ant_state is not a current physical observation. In
	// particular, never use a retained manual choice to label Auto's selection.
	a := contract.Antenna{Mode: mode, ObservedAt: time.Now().Unix()}
	for _, n := range antennaSwitches {
		r, err := m.Call("zwrt_bsp.ant", "get", fmt.Sprintf(`{"ant":"ANTENNA_%d"}`, n))
		if err != nil {
			return a, nil
		}
		state := integer(text(r, "antenna_state"))
		if state == nil {
			return a, nil
		}
		a.Switches = append(a.Switches, *state)
	}
	// Auto can switch while the four independent provider calls are in flight.
	// Require a second complete matching sample before naming a fixed pattern.
	second := make([]int, 0, len(antennaSwitches))
	for _, n := range antennaSwitches {
		r, err := m.Call("zwrt_bsp.ant", "get", fmt.Sprintf(`{"ant":"ANTENNA_%d"}`, n))
		if err != nil {
			return a, nil
		}
		state := integer(text(r, "antenna_state"))
		if state == nil {
			return a, nil
		}
		second = append(second, *state)
	}
	if slices.Equal(a.Switches, second) {
		a.Selected = antennaPatterns[fmt.Sprint(second)]
	}
	a.Switches = second
	return a, nil
}

// Diagnostics gathers the page's facts. Each is optional, so that one failed read
// cannot hide the rest.
func Diagnostics(m modem.Modem, releaseFile, eventsFile string, keep int) contract.Diagnostics {
	d := contract.Diagnostics{Events: []string{}}
	if identity, ok := m.(interface{ BasebandIdentity() (string, error) }); ok {
		if raw, err := identity.BasebandIdentity(); err == nil {
			d.ModemFirmware = basebandVersion(raw)
		}
	}
	if d.ModemFirmware == "" {
		d.Warnings = append(d.Warnings, "Modem firmware unavailable")
	}
	if raw, err := os.ReadFile(releaseFile); err == nil {
		d.Release = strings.TrimSpace(string(raw))
	}
	if raw, err := m.Read("AT+EGREG?"); err == nil {
		d.EnDC = parseEnDC(raw)
	} else {
		d.Warnings = append(d.Warnings, "EN-DC flags unavailable")
	}
	if raw, err := os.ReadFile(eventsFile); err == nil {
		lines := strings.Split(strings.TrimSpace(string(raw)), "\n")
		if len(lines) > keep {
			lines = lines[len(lines)-keep:]
		}
		d.Events = lines
	} else {
		d.Warnings = append(d.Warnings, "Service events unavailable")
	}
	return d
}

func basebandVersion(raw string) string {
	if len(raw) > 8192 {
		return ""
	}
	raw = strings.ReplaceAll(raw, `\r\n`, "\n")
	raw = strings.ReplaceAll(raw, "\r", "")
	version, complete := "", false
	for _, line := range strings.Split(raw, "\n") {
		line = strings.TrimSpace(line)
		if line == "ERROR" || strings.HasPrefix(line, "+CME ERROR") || strings.HasPrefix(line, "+CMS ERROR") {
			return ""
		}
		if line == "OK" {
			complete = true
		}
		if strings.HasPrefix(line, "MOLY.") {
			if version != "" || len(line) <= 5 || len(line) > 200 {
				return ""
			}
			for _, c := range line {
				if !(c >= 'A' && c <= 'Z' || c >= 'a' && c <= 'z' || c >= '0' && c <= '9' || c == '.' || c == '_' || c == '-') {
					return ""
				}
			}
			version = line
		}
	}
	if !complete {
		return ""
	}
	return version
}

// parseEnDC reads the flags after RAC in +EGREG:
// <n>,<stat>,<tac>,<ci>,<eAct>,<rac>,<nw_existence>,<roam>,<restricted>,<sib>,<available>.
// A short report leaves them unset.
func parseEnDC(raw string) *contract.EnDC {
	for _, line := range strings.Split(strings.ReplaceAll(raw, "\r", ""), "\n") {
		line = strings.TrimSpace(line)
		if !strings.HasPrefix(line, "+EGREG:") || strings.Contains(line, "(") {
			continue
		}
		f := fields(strings.TrimPrefix(line, "+EGREG:"))
		if len(f) < 11 {
			return nil
		}
		flag := func(v string) *bool {
			if v != "0" && v != "1" {
				return nil
			}
			on := v == "1"
			return &on
		}
		return &contract.EnDC{Restricted: flag(f[8]), Supported: flag(f[9]), Available: flag(f[10])}
	}
	return nil
}
