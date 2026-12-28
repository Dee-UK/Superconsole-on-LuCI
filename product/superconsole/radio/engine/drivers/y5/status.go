package y5

import (
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"sort"
	"strconv"
	"strings"
	"text/tabwriter"
	"time"
)

func printInfo(d map[string]any) {
	fmt.Printf("Modem information\n=================\nModel:    %s\nHardware: %s\nFirmware: %s\n",
		field(d, "ProductModel"), field(d, "HardwareVersion"), field(d, "SoftwareVersion"))
}

func printPrimary(d map[string]any) {
	fmt.Println("Primary radio\n=============")
	for _, x := range []struct{ mode, key string }{{"4G", "Item4G"}, {"5G", "Item5G"}} {
		fmt.Printf("\n%s\n%s\n", x.mode, strings.Repeat("-", len(x.mode)))
		item, ok := d[x.key].(map[string]any)
		if !ok || field(item, "Active_Band") == "-" {
			fmt.Println("Not connected")
			continue
		}
		chanKey, rsrp, rsrq, sinr, rssi, pfx, node, cell, global := "EARFCN", "RSRP", "RSRQ", "SINR", "RSSI", "LTE", "eNodeB_ID", "ECI", "ECGI"
		if x.mode == "5G" {
			chanKey, rsrp, rsrq, sinr, rssi, pfx, node, cell, global = "NARFCN", "SSB_RSRP", "SSB_RSRQ", "SSB_SINR", "NR_RSSI", "NR", "gNodeB_ID", "NCI", "NCGI"
		}
		fmt.Printf("Band %s  %s  PCI %s\n", bandLabel(x.mode, field(item, "Active_Band")), field(item, "BandWidth"), field(item, "PCI"))
		fmt.Printf("Signal: RSRP %s  RSRQ %s  SINR %s  RSSI %s\n",
			unit(field(item, rsrp), " dBm"), unit(field(item, rsrq), " dB"), unit(field(item, sinr), " dB"), unit(field(item, rssi), " dBm"))
		fmt.Printf("Channel: %s %s  DL %s  UL %s\n", chanKey, field(item, chanKey), field(item, "DL_FREQ"), field(item, "UL_FREQ"))
		fmt.Printf("Network: PLMN %s  TAC %s  %s %s  %s %s\n", field(item, "PLMN"), field(item, "TAC"), node, field(item, node), cell, field(item, cell))
		fmt.Printf("Global cell: %s\n", field(item, global))
		fmt.Printf("Link: DL %s MCS %s  UL %s MCS %s  CQI %s  Rank %s\n",
			field(item, "DL_MOD"), field(item, "DL_MCS"), field(item, "UL_MOD"), field(item, "UL_MCS"), field(item, pfx+"_CQI"), field(item, "Rank"))
		fmt.Printf("Power: %s dBm  PUSCH %s dBm  WAN %s\n", field(item, pfx+"_Power"), field(item, pfx+"_PUSCHPower"), field(item, "WAN_Interface_Status"))
	}
}

func printCA(groups []map[string]any) {
	fmt.Println("Carrier aggregation\n===================")
	var rows [][]string
	var ants [][2]string
	allBand := ""
	activeBands := map[string]bool{}
	for _, g := range groups {
		cells, _ := g["CACells"].([]any)
		for _, raw := range cells {
			c, ok := raw.(map[string]any)
			if !ok {
				continue
			}
			if strings.Contains(strings.ToUpper(field(c, "Index")), "PCC") {
				allBand = field(c, "AllBand")
				activeBands = bandsFromAllBand(allBand)
				break
			}
		}
	}
	if allBand != "" && allBand != "-" {
		fmt.Printf("\nLive CA: %s\n", allBand)
	}
	for _, g := range groups {
		cells, _ := g["CACells"].([]any)
		for _, raw := range cells {
			c, ok := raw.(map[string]any)
			if !ok {
				continue
			}
			f, bw := field(c, "FrequencyBandwidth"), "-"
			if p := strings.LastIndex(f, "/"); p >= 0 {
				bw = trimMHz(f[p+1:])
				f = trimMHz(f[:p])
			}
			band := bandLabel(field(c, "Type"), field(c, "Band"))
			index := field(c, "Index")
			// Y5 cainfo ACT_STATUS is often 0 for SCells that are still in the
			// live CA set (PCC AllBand + EDMFAPP status=1). Prefer AllBand when
			// present; fall back to ACT_STATUS.
			active := "no"
			if field(c, "ACT_STATUS") == "1" || activeBands[band] || strings.Contains(strings.ToUpper(index), "PCC") {
				active = "yes"
			}
			freq := f
			if freq != "-" && freq != "" {
				freq += " MHz"
			}
			rows = append(rows, []string{
				index,
				band,
				bw,
				field(c, "ARFCN"),
				field(c, "PCI"),
				unit(blankRadioMetric(field(c, "RSRP")), " dBm"),
				unit(blankRadioMetric(field(c, "RSRQ")), " dB"),
				unit(blankRadioMetric(field(c, "CINR")), " dB"),
				freq,
				active,
			})
			if a := cleanAntenna(field(c, "RSRPALL")); a != "" && strings.Contains(a, "(") {
				ants = append(ants, [2]string{index, a})
			}
		}
	}
	fmt.Println()
	printTable([]string{"Role", "Band", "BW", "ARFCN", "PCI", "RSRP", "RSRQ", "CINR", "Frequency", "Active"}, rows)
	if len(ants) > 0 {
		fmt.Println()
		w := 0
		for _, a := range ants {
			if len(a[0]) > w {
				w = len(a[0])
			}
		}
		for _, a := range ants {
			fmt.Printf("%-*s: per-antenna RSRP %s\n", w, a[0], a[1])
		}
	}
}

// bandsFromAllBand parses PCC summaries like "10MHz@B1+20MHz@B32+10MHz@B20".
func bandsFromAllBand(all string) map[string]bool {
	out := map[string]bool{}
	if all == "" || all == "-" {
		return out
	}
	for _, part := range strings.Split(all, "+") {
		part = strings.TrimSpace(part)
		if i := strings.Index(part, "@"); i >= 0 {
			b := strings.ToUpper(strings.TrimSpace(part[i+1:]))
			if b != "" {
				out[b] = true
			}
		}
	}
	return out
}

func printRadioConfig(c *Client, cfg Config) {
	fmt.Println()
	fmt.Println("Y5 radio configuration")
	fmt.Println("======================")
	w := tabwriter.NewWriter(os.Stdout, 0, 2, 2, ' ', 0)
	if mode, err := c.getMap(workModeEP); err == nil {
		pair(w, "Bearer", field(mode, "PreferredMode"))
	}
	if rows, err := c.bandRows(); err == nil {
		lte, nr := allowedBandLists(rows)
		pair(w, "LTE enabled", lte)
		pair(w, "NR enabled", nr)
	} else {
		pair(w, "LTE enabled", "(unavailable)")
		pair(w, "NR enabled", "(unavailable)")
	}
	if conf, cells, err := cellSnapshot(c); err == nil {
		lock := "off"
		// Router uses Config=PreferredListing when a preferred cell is armed
		// (same token as cell lock/show), not the shorter "Preferred".
		if conf == "PreferredListing" && len(cells) > 0 {
			var parts []string
			for _, cell := range cells {
				parts = append(parts, fmt.Sprintf("%s %s/%s", bandLabel(cell.Mode, cell.Band), cell.Earfcn, cell.PCI))
			}
			lock = strings.Join(parts, ", ")
		} else if conf == "PreferredListing" {
			lock = "Preferred Listing (empty list)"
		} else if conf != "" && conf != "AutoSelect" {
			lock = conf
		}
		pair(w, "Cell lock", lock)
	}
	w.Flush()
}

func allowedBandLists(rows []BandRow) (lte, nr string) {
	var lteN, nrN []int
	seenLTE, seenNR := map[int]bool{}, map[int]bool{}
	for _, r := range rows {
		n := bandNum(r.Band)
		switch strings.ToUpper(r.Mode) {
		case "4G", "LTE":
			if !seenLTE[n] {
				seenLTE[n] = true
				lteN = append(lteN, n)
			}
		case "5G", "NR":
			if !seenNR[n] {
				seenNR[n] = true
				nrN = append(nrN, n)
			}
		}
	}
	sort.Ints(lteN)
	sort.Ints(nrN)
	return joinBandNums(lteN), joinBandNums(nrN)
}

func joinBandNums(bands []int) string {
	if len(bands) == 0 {
		return "-"
	}
	parts := make([]string, len(bands))
	for i, b := range bands {
		parts[i] = strconv.Itoa(b)
	}
	return strings.Join(parts, ",")
}

func pair(w *tabwriter.Writer, key, value string) {
	fmt.Fprintf(w, "%s\t%s\n", key, value)
}

func runInfo(c *Client, g Globals) {
	d, err := c.getMap(deviceEP)
	if err != nil {
		fail("info: %v", err)
	}
	if g.jsonOut {
		printJSON(d)
		return
	}
	printInfo(d)
}

// runStatus prints primary radio plus the CA/SCC table (web API), matching
// mc7510ctl's default `status`. `status full` switches to AT+EDMFAPP detail
// via SSH ATCI (same layout as mc7510ctl status full).
func runStatus(c *Client, cfg Config, g Globals, full bool) {
	primary, err := c.radio()
	if err != nil {
		fail("status: %v", err)
	}
	if full {
		runStatusFull(c, cfg, g, primary)
		return
	}
	ca, err := c.getItems(caEP)
	if err != nil {
		fail("status: %v", err)
	}
	if g.jsonOut {
		printJSON(map[string]any{"primary": primary, "ca": ca})
		return
	}
	printPrimary(primary)
	fmt.Println()
	printCA(ca)
	printRadioConfig(c, cfg)
}

func runTune(c *Client, cfg Config, g Globals, args []string) {
	dur, inter := cfg.TuneDuration, cfg.TuneInterval
	for i, x := range args {
		if x == "--duration" && i+1 < len(args) {
			dur, _ = strconv.ParseFloat(args[i+1], 64)
		}
		if x == "--interval" && i+1 < len(args) {
			inter, _ = strconv.ParseFloat(args[i+1], 64)
		}
	}
	fmt.Printf("Monitoring primary RSRP/CINR for %g seconds, every %g seconds. Press Ctrl-C to stop.\n", dur, inter)
	end := time.Now().Add(time.Duration(dur * float64(time.Second)))
	for dur == 0 || time.Now().Before(end) {
		items, err := c.getItems(caEP)
		ts := time.Now().Format("15:04:05")
		if err != nil {
			fmt.Printf("%s  unavailable: %v\n", ts, err)
		} else {
			var parts []string
			for _, group := range items {
				cells, _ := group["CACells"].([]any)
				for _, raw := range cells {
					m, _ := raw.(map[string]any)
					if strings.Contains(strings.ToUpper(field(m, "Index")), "PCC") {
						parts = append(parts, fmt.Sprintf("%s %s  RSRP %s  CINR %s",
							field(m, "Type"), bandLabel(field(m, "Type"), field(m, "Band")),
							unit(field(m, "RSRP"), " dBm"), unit(field(m, "CINR"), " dB")))
					}
				}
			}
			if g.jsonOut {
				printJSON(map[string]any{"time": ts, "carriers": parts})
			} else {
				fmt.Printf("%s  %s\n", ts, strings.Join(parts, "  |  "))
			}
		}
		time.Sleep(time.Duration(inter * float64(time.Second)))
	}
}

func runModeShow(c *Client, g Globals) {
	env, err := c.request("GET", modeOptionsEP, nil)
	if err != nil {
		fail("mode show: %v", err)
	}
	var di struct {
		Items []string `json:"Items"`
	}
	_ = json.Unmarshal(env.Data, &di)
	cur, err := c.getMap(workModeEP)
	if err != nil {
		fail("mode show: %v", err)
	}
	if g.jsonOut {
		printJSON(map[string]any{"current": field(cur, "PreferredMode"), "supported": di.Items})
		return
	}
	fmt.Printf("Current mode: %s\nSupported modes:\n", field(cur, "PreferredMode"))
	for _, x := range di.Items {
		mark := ""
		if x == field(cur, "PreferredMode") {
			mark = " (current)"
		}
		fmt.Printf("  %s%s\n", x, mark)
	}
}

func runModeSet(c *Client, cfg Config, g Globals, args []string) {
	if len(args) != 3 {
		fail("mode set requires a mode value")
	}
	wanted := strings.ToLower(args[2])
	env, err := c.request("GET", modeOptionsEP, nil)
	if err != nil {
		fail("mode set: %v", err)
	}
	var di struct {
		Items []string `json:"Items"`
	}
	_ = json.Unmarshal(env.Data, &di)
	cur, err := c.getMap(workModeEP)
	if err != nil {
		fail("mode set: %v", err)
	}
	match := ""
	for _, x := range di.Items {
		lx := strings.ToLower(x)
		if strings.Contains(lx, wanted) ||
			(wanted == "lte" && strings.Contains(lx, "4g")) ||
			(wanted == "auto" && (strings.Contains(lx, "auto") || strings.Contains(lx, "best"))) {
			match = x
			break
		}
	}
	if match == "" {
		fail("the router did not advertise mode %q", args[2])
	}
	fmt.Printf("Proposed change:\n  Mode: %s -> %s\n", field(cur, "PreferredMode"), match)
	if !confirmChange(cfg, g, "Set radio mode to "+match, true) {
		return
	}
	cur["PreferredMode"] = match
	if _, err := c.request("POST", workModeEP, cur); err != nil {
		fail("mode set: %v", err)
	}
	fmt.Printf("OK: mode set to %s\n", match)
}

func runModeCommand(c *Client, cfg Config, g Globals, args []string) {
	if len(args) == 1 || (len(args) == 2 && args[1] == "show") {
		runModeShow(c, g)
		return
	}
	if len(args) >= 2 && args[1] == "set" {
		runModeSet(c, cfg, g, args)
		return
	}
	fail("mode requires show|set")
}

func runReboot(c *Client, cfg Config, g Globals) {
	fmt.Println("Proposed change:\n  Soft reboot the modem")
	if !confirmChange(cfg, g, "Reboot the modem", true) {
		return
	}
	_, err := c.request("POST", rebootEP, map[string]any{})
	if err != nil {
		fmt.Println("The router disconnected while accepting the reboot request; it is restarting.")
		return
	}
	fmt.Println("OK: reboot accepted; the modem is restarting")
}

func runLogs(c *Client, args []string) {
	if len(args) < 2 || args[1] != "syslog" {
		fail("logs requires syslog [FILE]")
	}
	name := time.Now().Format("syslog-20060102-150405.tar.gz")
	if len(args) >= 3 {
		name = expandHome(args[2])
	}
	env, err := c.request("POST", syslogEP, map[string]any{})
	if err != nil {
		fail("logs syslog: %v", err)
	}
	d, _ := asMap(env.Data)
	u := field(d, "SyslogUrl")
	if u == "-" {
		fail("syslog response did not contain data.SyslogUrl")
	}
	base, _ := url.Parse(c.router + "/")
	rel, _ := url.Parse(u)
	req, _ := http.NewRequest("GET", base.ResolveReference(rel).String(), nil)
	req.Header.Set("Authorization", c.token)
	req.Header.Set("Cookie", "Authorization="+c.token+"; language=en")
	resp, err := c.http.Do(req)
	if err != nil {
		fail("logs syslog: %v", err)
	}
	defer resp.Body.Close()
	b, err := io.ReadAll(resp.Body)
	if err != nil {
		fail("logs syslog: %v", err)
	}
	if err := os.WriteFile(name, b, 0644); err != nil {
		fail("logs syslog: %v", err)
	}
	fmt.Printf("Saved router syslog to %s\n", name)
}
