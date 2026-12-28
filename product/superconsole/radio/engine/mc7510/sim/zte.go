package sim

import (
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"

	"modemctl/mc7510/modem"
)

// Firmware is a simulated MC7510, modelled on the behaviour in
// docs/reference/mc7510/PROTOCOL-RECORD.md. Its faults use the same queue as Device,
// with "change" matching a setter's method name and "at" matching any AT write.
type Firmware struct {
	Mode            string   `json:"mode"`
	Bearer          string   `json:"bearer"`
	GSM             uint64   `json:"gsm"`
	WCDMA           uint64   `json:"wcdma"`
	LTE             []int    `json:"lte"`
	SA              []int    `json:"sa"`
	NSA             []int    `json:"nsa"`
	Antenna         string   `json:"antenna"`
	AntennaSwitches []int    `json:"antenna_switches,omitempty"`
	LockLTE         string   `json:"lock_lte"`
	LockNR          string   `json:"lock_nr"`
	LockSA          string   `json:"lock_sa"` // has no readback, so only tests can see it
	PCI             int      `json:"pci"`
	EARFCN          int      `json:"earfcn"`
	Down            bool     `json:"down,omitempty"`
	Boots           int      `json:"boots"`
	Writes          []string `json:"writes,omitempty"` // every setter call and AT write received
	Faults          []Fault  `json:"faults,omitempty"`
	WANDown         bool     `json:"wan_down,omitempty"` // registered, but with no data interface
	Unstable        bool     `json:"unstable,omitempty"` // the connection stays down after a change
	SBPID           int      `json:"sbpid"`
	Feature         bool     `json:"feature"`
	Combos          []string `json:"combos,omitempty"`
}

// ZTE is the modem.Writer for one simulated firmware.
type ZTE struct{ Dir string }

func (z ZTE) path() string { return filepath.Join(z.Dir, "firmware.json") }

// CreateFirmware writes a firmware's starting state.
func CreateFirmware(dir string, f Firmware) error {
	if err := os.WriteFile(filepath.Join(dir, "boot_id"), []byte("boot-0\n"), 0o600); err != nil {
		return err
	}
	return saveFirmware(ZTE{dir}.path(), &f)
}

// LoadFirmware reads the firmware's current state.
func LoadFirmware(dir string) (*Firmware, error) {
	raw, err := os.ReadFile(ZTE{dir}.path())
	if err != nil {
		return nil, err
	}
	f := &Firmware{}
	return f, json.Unmarshal(raw, f)
}

func saveFirmware(path string, f *Firmware) error {
	raw, err := json.Marshal(f)
	if err != nil {
		return err
	}
	if err := os.WriteFile(path+".new", raw, 0o600); err != nil {
		return err
	}
	return os.Rename(path+".new", path)
}

// UpdateFirmware changes the simulated firmware, as a test or another process might.
func UpdateFirmware(dir string, change func(*Firmware)) error {
	f, err := LoadFirmware(dir)
	if err != nil {
		return err
	}
	change(f)
	return saveFirmware(ZTE{dir}.path(), f)
}

func (z ZTE) load() (*Firmware, error) { return LoadFirmware(z.Dir) }

func (f *Firmware) take(on, key string) string {
	for i, x := range f.Faults {
		if x.On == on && (x.Key == "" || x.Key == key) {
			f.Faults = append(f.Faults[:i:i], f.Faults[i+1:]...)
			return x.Do
		}
	}
	return ""
}

// Call answers the reads the adapter makes.
func (z ZTE) Call(object, method string, args ...string) (map[string]any, error) {
	f, err := z.load()
	if err != nil {
		return nil, err
	}
	switch object + "." + method {
	case "zte_nwinfo_api.nwinfo_get_netinfo":
		n := map[string]any{"net_select": f.Mode, "network_type": f.Bearer, "lock_lte_cell": f.LockLTE, "lock_nr_cell": f.LockNR,
			"lte_pci": strconv.Itoa(f.PCI), "wan_active_channel": float64(f.EARFCN)}
		if !f.Down {
			n["lteca"] = fmt.Sprintf("%d,3,0,%d,20", f.PCI, f.EARFCN)
		}
		return n, nil
	case "uci.get":
		return map[string]any{"values": map[string]any{"as_mode": f.Antenna}}, nil
	case "zwrt_bsp.ant.get":
		var q struct {
			Ant string `json:"ant"`
		}
		if len(args) != 1 || json.Unmarshal([]byte(args[0]), &q) != nil {
			return nil, errors.New("invalid antenna read")
		}
		n, err := strconv.Atoi(strings.TrimPrefix(q.Ant, "ANTENNA_"))
		if err != nil || n < 5 || n > 8 {
			return nil, errors.New("unknown antenna")
		}
		positions := f.AntennaSwitches
		if len(positions) != 4 {
			positions = antennaPositions(f.Antenna)
		}
		return map[string]any{"antenna_state": positions[n-5]}, nil
	case "network.interface.dump":
		return map[string]any{"interface": []any{map[string]any{"interface": "zte_wan", "up": !f.Down && !f.WANDown}}}, nil
	case "zwrt_zte_mdm.api.get_zwrt_common_info":
		return map[string]any{"wa_inner_version": "BD_LIVUKMC7510V1.0.0B05"}, nil
	}
	return nil, errors.New("no such read")
}

func packed(bands []int, words int) string {
	w := make([]uint32, words)
	for _, b := range bands {
		w[(b-1)/32] |= 1 << ((b - 1) % 32)
	}
	var s strings.Builder
	for _, v := range w {
		fmt.Fprintf(&s, "%08X", v)
	}
	return s.String()
}

// Read answers the fixed AT reads.
func (z ZTE) Read(command string) (string, error) {
	f, err := z.load()
	if err != nil {
		return "", err
	}
	switch command {
	case "AT+EPBSE?":
		w := [8]uint32{}
		for _, b := range f.LTE {
			w[(b-1)/32] |= 1 << ((b - 1) % 32)
		}
		return fmt.Sprintf("+EPBSE: %d,%d,%d,%d,%d,%d,%d,%d,%d,%d\r\nOK\r\n", f.GSM, f.WCDMA, w[0], w[1], w[2], w[3], w[4], w[5], w[6], w[7]), nil
	case "AT+ESBP?":
		return fmt.Sprintf("+ESBP: 0,%d,\"SIM\"\r\nOK\r\n", f.SBPID), nil
	case `AT+ESBP=7,"SBP_CONFIG_CA_COMB_BY_SBPID"`:
		on := 0
		if f.Feature {
			on = 1
		}
		return fmt.Sprintf("+ESBP: %d\r\nOK\r\n", on), nil
	case "AT+ECASW?":
		return "+ECASW: 1\r\nOK\r\n", nil
	case "AT+ECACOMB=0,0":
		return "+ECACOMB: \"" + strings.Join(f.Combos, ";") + "\"\r\nOK\r\n", nil
	case "AT+EPBSEH?":
		return fmt.Sprintf("+EPBSEH: 0,0,\"%s\",\"%s\",\"%s\"\r\nOK\r\n", packed(f.LTE, 8), packed(f.SA, 8), packed(f.NSA, 8)), nil
	}
	return "", errors.New("no such read")
}

// Query answers no raw reads.
func (z ZTE) Query(string) (string, error) { return "", errors.New("no such read") }

func list(raw string) []int {
	out := []int{}
	for _, p := range strings.Split(raw, ",") {
		if n, err := strconv.Atoi(p); err == nil {
			out = append(out, n)
		}
	}
	sort.Ints(out)
	return out
}

// faulted handles what every write fault has in common: true means the firmware does
// nothing, and err is what the caller sees.
func (f *Firmware) faulted(do string) (skip bool, err error) {
	switch do {
	case Refuse:
		return true, fmt.Errorf("%w: simulated", modem.ErrRejected)
	case TimeoutLost:
		return true, errors.New("the simulated modem did not answer")
	case TimeoutApplied:
		return false, errors.New("the simulated modem did not answer")
	case Stick:
		return true, nil
	case Drop:
		f.Down = true
	}
	return false, nil
}

// Change is ZTE's setters.
func (z ZTE) Change(object, method, args string) error {
	f, err := z.load()
	if err != nil {
		return err
	}
	var a map[string]string
	if err := json.Unmarshal([]byte(args), &a); err != nil {
		return err
	}
	f.Writes = append(f.Writes, method+" "+args)
	do := f.take("change", method)
	skip, failure := f.faulted(do)
	reconnected := do != Drop && !f.Unstable
	if !skip {
		switch method {
		case "nwinfo_set_netselect":
			f.Mode = a["net_select"]
		case "nwinfo_set_nrbandlock":
			switch a["nr5g_type"] {
			case "0":
				f.SA = list(a["nr5g_band"])
			case "1":
				f.NSA = list(a["nr5g_band"])
			case "2":
				f.SA, f.NSA = list(a["nr5g_band"]), list(a["nr5g_band"])
			}
		case "nwinfo_set_odu_as_mode":
			if len(f.AntennaSwitches) != 4 {
				f.AntennaSwitches = antennaPositions(f.Antenna)
			}
			f.Antenna = a["odu_as_mode"]
			if do != Hang && f.Antenna != "auto" {
				f.AntennaSwitches = antennaPositions(f.Antenna)
			}
		case "nwinfo_lock_lte_cell":
			f.LockLTE = a["lock_lte_pci"] + "," + a["lock_lte_earfcn"]
			if do != Hang {
				f.obey()
			}
		case "nwinfo_lock_nr_cell":
			f.LockNR = a["lock_nr_pci"] + "," + a["lock_nr_earfcn"] + "," + a["lock_nr_cell_band"]
		case "nwinfo_set_sa_celllock":
			f.LockSA = a["PCI"] + "," + a["Arfcn"] + "," + a["SCS"]
		case "reboot":
			if object != "system" || args != "{}" {
				return fmt.Errorf("native reboot contract changed")
			}
			f.Boots++
			if err := os.WriteFile(filepath.Join(z.Dir, "boot_id"), []byte(fmt.Sprintf("boot-%d\n", f.Boots)), 0o600); err != nil {
				return err
			}
		}
	}
	if reconnected {
		f.Down = false
	}
	if f.Unstable {
		f.Down = true
	}
	if err := saveFirmware(z.path(), f); err != nil {
		return err
	}
	if do == CrashAfter || do == CrashBefore {
		die()
	}
	return failure
}

// obey moves to the locked cell, unless the lock is one the network will not honour.
func (f *Firmware) obey() {
	p := strings.Split(f.LockLTE, ",")
	if len(p) == 2 && p[0] != "0" && f.take("obey", "") != Stick {
		f.PCI, _ = strconv.Atoi(p[0])
		f.EARFCN, _ = strconv.Atoi(p[1])
	}
}

var epbse = regexp.MustCompile(`^AT\+EPBSE=([0-9,]+)$`)

// SetLTEBands is AT+EPBSE. A write that loses the GSM or WCDMA mask is what the real
// command does if they are not carried over, so a test can see it here.
func (z ZTE) SetLTEBands(command string) error {
	f, err := z.load()
	if err != nil {
		return err
	}
	f.Writes = append(f.Writes, command)
	skip, failure := f.faulted(f.take("at", ""))
	if m := epbse.FindStringSubmatch(command); m != nil && !skip {
		v := strings.Split(m[1], ",")
		f.GSM, _ = strconv.ParseUint(v[0], 10, 64)
		f.WCDMA, _ = strconv.ParseUint(v[1], 10, 64)
		f.LTE = []int{}
		for i, word := range v[2:] {
			n, _ := strconv.ParseUint(word, 10, 32)
			for bit := 0; bit < 32; bit++ {
				if n&(1<<bit) != 0 {
					f.LTE = append(f.LTE, i*32+bit+1)
				}
			}
		}
	}
	if err := saveFirmware(z.path(), f); err != nil {
		return err
	}
	return failure
}

// Reselect is AT+COPS=0, which a test can have the modem ignore.
func (z ZTE) Reselect() error {
	f, err := z.load()
	if err != nil {
		return err
	}
	f.Writes = append(f.Writes, "AT+COPS=0")
	return saveFirmware(z.path(), f)
}

// Raw takes any command.
func (z ZTE) Raw(command string) (string, error) {
	f, err := z.load()
	if err != nil {
		return "", err
	}
	f.Writes = append(f.Writes, command)
	skip, failure := f.faulted(f.take("at", ""))
	if !skip && strings.HasPrefix(command, `AT+ESBP=5,"SBP_CONFIG_CA_COMB_BY_SBPID",`) {
		f.Feature = strings.HasSuffix(command, ",1")
	}
	if err := saveFirmware(z.path(), f); err != nil {
		return "", err
	}
	if errors.Is(failure, modem.ErrRejected) {
		return "+CME ERROR: 100\r\n", failure
	}
	return "OK\r\n", failure
}

func antennaPositions(mode string) []int {
	switch mode {
	case "front_directional":
		return []int{3, 3, 4, 4}
	case "rear_directional":
		return []int{2, 2, 4, 4}
	case "omni":
		return []int{1, 1, 1, 1}
	}
	return []int{5, 5, 1, 1}
}
