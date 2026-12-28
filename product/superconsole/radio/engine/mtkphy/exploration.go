package mtkphy

// Temporary product observations. Only fixed, non-resetting snapshot reads belong
// here; subscription controls and read-and-clear KPI families are excluded.
import (
	"encoding/csv"
	"encoding/json"
	"errors"
	"io"
	"modemctl/measurement"
	"os"
	"sort"
	"strconv"
	"strings"
	"time"
)

type Exploration struct {
	Schema              int            `json:"schema"`
	Scope               string         `json:"scope"`
	StartedAt           int64          `json:"started_at"`
	ObservedAt          int64          `json:"observed_at"`
	BootID              string         `json:"boot_id"`
	Configuration       string         `json:"configuration,omitempty"`
	ConfigurationStable bool           `json:"configuration_stable"`
	Reports             map[string]any `json:"reports"`
	Unavailable         []string       `json:"unavailable"`
}

// ExplorationPlan is provider-owned protocol, never an arbitrary command input.
func ExplorationPlan(scope string) (map[string]string, error) {
	switch scope {
	case "performance":
		return map[string]string{
			"lte_rate": "AT+EDMFAPP=6,11,7", "nr_rate": "AT+EDMFAPP=6,11,11",
			"rlc": "AT+EDMFAPP=6,23", "grants": "AT+EDMFAPP=6,22"}, nil
	case "health":
		return map[string]string{
			"lte_rach": "AT+EDMFAPP=6,14,7", "nr_rach": "AT+EDMFAPP=6,14,11",
			"lte_handover": "AT+EDMFAPP=6,15,7", "nr_handover": "AT+EDMFAPP=6,15,11",
			"lte_rrc": "AT+EDMFAPP=6,16,7", "nr_rrc": "AT+EDMFAPP=6,16,11",
			"scg": "AT+EDMFAPP=6,17", "lte_bler": "AT+EDMFAPP=6,18", "nr_bler": "AT+EDMFAPP=6,12"}, nil
	}
	return nil, errors.New("unknown observation scope")
}

// CollectExploration is called under the existing provider/service ownership.
// Stop after the first transport failure; optional reports remain unavailable.
func CollectExploration(read func(string) (string, error), scope string, short bool) (Exploration, error) {
	plan, err := ExplorationPlan(scope)
	if err != nil {
		return Exploration{}, err
	}
	frames := map[string]string{}
	start := time.Now().Unix()
	deadline := time.Now().Add(20 * time.Second)
	frames["before"], err = read("AT+EDMFAPP=6,4")
	if err == nil {
		for _, key := range explorationKeys(scope) {
			if time.Now().After(deadline) {
				break
			}
			text, e := read(plan[key])
			if e != nil {
				break
			}
			frames[key] = text
		}
		if time.Now().Before(deadline) {
			frames["after"], _ = read("AT+EDMFAPP=6,4")
		}
	}
	return ParseExploration(scope, frames, short, start), nil
}
func explorationKeys(scope string) []string {
	if scope == "performance" {
		return []string{"lte_rate", "nr_rate", "rlc", "grants"}
	}
	return []string{"lte_rach", "nr_rach", "lte_handover", "nr_handover", "lte_rrc", "nr_rrc", "scg", "lte_bler", "nr_bler"}
}
func diagnosticRows(text string, selector string) [][]string {
	if len(text) > 32768 {
		return nil
	}
	var rows [][]string
	for _, line := range strings.Split(strings.ReplaceAll(text, "\r", "\n"), "\n") {
		line = strings.TrimSpace(line)
		if !strings.HasPrefix(line, "+EDMFAPP:") {
			continue
		}
		f, err := csv.NewReader(strings.NewReader(strings.TrimSpace(strings.TrimPrefix(line, "+EDMFAPP:")))).Read()
		if err != nil || len(f) < 2 {
			continue
		}
		for i := range f {
			f[i] = strings.TrimSpace(f[i])
		}
		if f[0] == "6" && f[1] == selector {
			rows = append(rows, f[2:])
		}
	}
	return rows
}
func unsigned(fields []string) ([]string, bool) {
	out := make([]string, len(fields))
	for i, s := range fields {
		n, err := strconv.ParseUint(s, 10, 64)
		if err != nil {
			return nil, false
		}
		out[i] = strconv.FormatUint(n, 10)
	}
	return out, true
}
func configuration(text string, short bool) string {
	report, err := parseCarrierReport(text, short)
	if err != nil || len(report.Carriers) == 0 {
		return ""
	}
	// Identity and configured DL/UL bandwidth only; scheduling changes are not a
	// configuration change. Sorted named records avoid collection-order effects.
	var keys []string
	for _, c := range report.Carriers {
		if c.StatusCode != nil && *c.StatusCode != 2 {
			continue
		}
		b, _ := json.Marshal([]any{c.RAT, c.Role, c.Band, c.PCI, c.ARFCN, c.DLBandwidthCode, c.ULBandwidthCode, c.ULConfigured})
		keys = append(keys, string(b))
	}
	sort.Strings(keys)
	return strings.Join(keys, ";")
}
func ParseExploration(scope string, frames map[string]string, short bool, started int64) Exploration {
	boot, _ := os.ReadFile("/proc/sys/kernel/random/boot_id")
	out := Exploration{Schema: 1, Scope: scope, StartedAt: started, ObservedAt: time.Now().Unix(), BootID: strings.TrimSpace(string(boot)), Reports: map[string]any{}, Unavailable: []string{}}
	out.Configuration = configuration(frames["before"], short)
	out.ConfigurationStable = out.Configuration != "" && out.Configuration == configuration(frames["after"], short)
	for _, key := range explorationKeys(scope) {
		selector := ""
		var names []string
		rat := ""
		switch key {
		case "lte_rate", "nr_rate":
			selector = "11"
			names = []string{"dl_mbps", "retained_dl_peak_mbps", "ul_mbps", "retained_ul_peak_mbps"}
		case "rlc":
			selector = "23"
			names = []string{"lte_dl", "lte_ul", "nr_dl", "nr_ul"}
		case "lte_rach", "nr_rach":
			selector = "14"
			names = []string{"attempts", "failures"}
		case "lte_handover", "nr_handover":
			selector = "15"
			names = []string{"attempts", "failures"}
		case "lte_rrc":
			selector = "16"
			names = []string{"requests", "failures", "connection_time_raw", "radio_link_failures", "reconfiguration_reestablishments", "handover_reestablishments", "other_reestablishments", "successful_reestablishments"}
		case "nr_rrc":
			selector = "16"
			names = []string{"requests", "failures", "radio_link_failures", "reconfiguration_reestablishments", "handover_reestablishments", "other_reestablishments", "successful_reestablishments"}
		case "scg":
			selector = "17"
			names = []string{"changes", "failed_changes", "failures"}
		case "lte_bler":
			selector = "18"
		case "nr_bler":
			selector = "12"
		case "grants":
			selector = "22"
		}
		if strings.HasPrefix(key, "lte_") {
			rat = "7"
		}
		if strings.HasPrefix(key, "nr_") {
			rat = "11"
		}
		rows := diagnosticRows(frames[key], selector)
		valid := false
		if len(names) > 0 && len(rows) == 1 {
			f := rows[0]
			if key == "nr_rrc" && (len(f) == 2 || (len(f) == 3 && f[0] == rat)) {
				names = names[:2]
			}
			if rat != "" && selector != "12" && selector != "18" && len(f) == len(names)+1 && f[0] == rat {
				f = f[1:]
			}
			if v, ok := unsigned(f); ok && len(v) == len(names) {
				m := map[string]any{}
				for i, name := range names {
					m[name] = v[i]
				}
				if selector == "11" {
					for i, name := range names {
						n, _ := strconv.ParseUint(v[i], 10, 32)
						if _, e := strconv.ParseUint(v[i], 10, 32); e != nil {
							m = nil
							break
						}
						m[name] = float64(n) * 0.008
					}
				}
				if m != nil {
					out.Reports[key] = m
					valid = true
				}
			}
		} else if selector == "12" || selector == "18" {
			var directions []any
			seen := map[string]bool{}
			for _, f := range rows {
				if len(f) < 2 || seen[f[0]] || (f[0] != "0" && f[0] != "1") {
					continue
				}
				count, e := strconv.Atoi(f[1])
				factor := 1
				if selector == "12" {
					factor = 2
				}
				v, ok := unsigned(f[2:])
				if e != nil || count < 0 || count > 8 || !ok || len(v) != count*factor {
					continue
				}
				direction := "DL"
				if f[0] == "1" {
					direction = "UL"
				}
				d := map[string]any{"direction": direction, "values_raw": v}
				if factor == 2 {
					d["initial_raw"] = v[:count]
					d["values_raw"] = v[count:]
				}
				directions = append(directions, d)
				seen[f[0]] = true
			}
			if len(directions) > 0 {
				out.Reports[key] = directions
				valid = true
			}
		} else if selector == "22" {
			grants := []any{}
			for _, f := range rows {
				if len(f) != 3 || !carrierRole.MatchString(f[0]) {
					continue
				}
				v, ok := unsigned(f[1:])
				if !ok {
					continue
				}
				g := map[string]any{"role": f[0], "ul_grants": v[0], "dl_grants": v[1]}
				if out.ConfigurationStable {
					topology, _ := parseCarrierReport(frames["before"], short)
					for _, c := range topology.Carriers {
						if c.RawRole == f[0] && measurement.DownlinkOnly(c.RAT, c.Band) {
							g["ul_grants"] = nil
							g["ul_unavailable_reason"] = "supplemental_downlink"
						}
					}
				}
				grants = append(grants, g)
			}
			if len(grants) > 0 {
				out.Reports[key] = grants
				valid = true
			}
		}
		if !valid {
			out.Unavailable = append(out.Unavailable, key)
		}
	}
	return out
}
func DecodeExploration(in io.Reader, out io.Writer, short bool) error {
	var batch struct {
		Scope     string            `json:"scope"`
		Frames    map[string]string `json:"frames"`
		StartedAt int64             `json:"started_at"`
	}
	data, err := io.ReadAll(io.LimitReader(in, 262145))
	if err != nil {
		return err
	}
	if len(data) > 262144 {
		return errors.New("oversized observation batch")
	}
	if err = json.Unmarshal(data, &batch); err != nil {
		return err
	}
	if _, err = ExplorationPlan(batch.Scope); err != nil {
		return err
	}
	return json.NewEncoder(out).Encode(ParseExploration(batch.Scope, batch.Frames, short, batch.StartedAt))
}
