package y5

import (
	"flag"
	"fmt"
	"io"
	"sort"
	"strings"
)

func knownBands(cfg Config) map[string]bool {
	out := map[string]bool{}
	for mode, bands := range cfg.Factory {
		for _, b := range bands {
			out[mode+":"+b] = true
		}
	}
	return out
}

func showBands(c *Client, cfg Config, g Globals) {
	rows, err := c.bandRows()
	if err != nil {
		fail("bands show: %v", err)
	}
	if g.jsonOut {
		printJSON(rows)
		return
	}
	present := map[string]bool{}
	for _, r := range rows {
		present[r.Mode+":"+r.Band] = true
	}
	known := knownBands(cfg)
	for _, mode := range []string{"4G", "5G"} {
		fmt.Printf("\n%s\n%s\n", mode, strings.Repeat("-", len(mode)))
		var bands []string
		for k := range known {
			if strings.HasPrefix(k, mode+":") {
				bands = append(bands, strings.TrimPrefix(k, mode+":"))
			}
		}
		sort.Slice(bands, func(i, j int) bool { return bandNum(bands[i]) < bandNum(bands[j]) })
		for _, b := range bands {
			status := "Block"
			if present[mode+":"+b] {
				status = "Allow"
			}
			fmt.Printf("%-5s %s\n", b, status)
		}
	}
	fmt.Printf("\nAllowed: %d band(s)  Blocked: %d band(s)  Table rows: %d\n",
		len(present), len(known)-len(present), len(rows))
}

func parseBandArgs(allow bool, args []string) (map[string]bool, error) {
	target := map[string]bool{}
	fs := flag.NewFlagSet("bands", flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	lteList := fs.String("lte", "", "comma-separated LTE bands")
	nrList := fs.String("nr", "", "comma-separated NR bands")
	// Accept mc7510-style -sa/-nsa as aliases for -nr on this platform.
	saList := fs.String("sa", "", "alias of -nr")
	nsaList := fs.String("nsa", "", "alias of -nr")
	if err := fs.Parse(args); err != nil {
		return nil, err
	}
	addList := func(mode, raw string) {
		for _, part := range strings.Split(raw, ",") {
			part = strings.ToUpper(strings.TrimSpace(part))
			if part == "" {
				continue
			}
			if mode == "4G" && !strings.HasPrefix(part, "B") {
				part = "B" + strings.TrimPrefix(part, "B")
			}
			if mode == "5G" && !strings.HasPrefix(part, "N") {
				part = "N" + strings.TrimPrefix(part, "N")
			}
			target[mode+":"+part] = true
		}
	}
	addList("4G", *lteList)
	addList("5G", *nrList)
	addList("5G", *saList)
	addList("5G", *nsaList)
	for _, raw := range fs.Args() {
		for _, part := range strings.Split(raw, ",") {
			part = strings.ToUpper(strings.TrimSpace(part))
			if part == "" {
				continue
			}
			mode := "4G"
			if strings.HasPrefix(part, "N") {
				mode = "5G"
			} else if !strings.HasPrefix(part, "B") {
				if allow {
					// bare number defaults to LTE unless prefixed
				}
				part = "B" + part
			}
			target[mode+":"+part] = true
		}
	}
	_ = allow
	if len(target) == 0 {
		return nil, fmt.Errorf("requires at least one band (-lte / -nr or positional)")
	}
	return target, nil
}

func runBandsChange(c *Client, cfg Config, g Globals, allow bool, args []string) {
	verb := "block"
	if allow {
		verb = "allow"
	}
	target, err := parseBandArgs(allow, args)
	if err != nil {
		fail("bands %s: %v", verb, err)
	}
	rows, err := c.bandRows()
	if err != nil {
		fail("bands %s: %v", verb, err)
	}
	var ops []BandRow
	if allow {
		present := map[string]bool{}
		for _, r := range rows {
			present[r.Mode+":"+r.Band] = true
		}
		for k := range target {
			if present[k] {
				continue
			}
			parts := strings.SplitN(k, ":", 2)
			ops = append(ops, BandRow{Mode: parts[0], Band: parts[1], OperateType: "insert"})
		}
	} else {
		for _, r := range rows {
			if target[r.Mode+":"+r.Band] {
				r.OperateType = "delete"
				ops = append(ops, r)
			}
		}
	}
	if len(ops) == 0 {
		fmt.Println("No changes required.")
		return
	}
	fmt.Println("Proposed changes:")
	for _, r := range ops {
		action := "Remove"
		if r.OperateType == "insert" {
			action = "Add"
		}
		fmt.Printf("  %s: %s %s\n", action, r.Mode, r.Band)
	}
	if !confirmChange(cfg, g, fmt.Sprintf("bands %s", verb), true) {
		return
	}
	// Only insert/delete — never send OperateType "none" (web UI bug).
	if _, err := c.request("POST", bandEP, map[string]any{"Items": ops}); err != nil {
		fail("bands %s: %v", verb, err)
	}
	fmt.Printf("OK: bands %s\n", verb)
	fmt.Println("Change accepted; the modem may briefly reconnect.")
}

// parseBandSetArgs parses definitive -lte / -sa / -nsa / -nr lists.
// Omitted flags mean "leave that generation unchanged". On Y5, SA/NSA/NR
// share one 5G table: provided -sa/-nsa/-nr lists are unioned.
func parseBandSetArgs(args []string) (lte map[string]bool, nr map[string]bool, setLTE, setNR bool, err error) {
	fs := flag.NewFlagSet("bands set", flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	lteList := fs.String("lte", "", "definitive comma-separated LTE bands")
	nrList := fs.String("nr", "", "definitive comma-separated NR bands")
	saList := fs.String("sa", "", "alias of -nr (Y5 has one NR table)")
	nsaList := fs.String("nsa", "", "alias of -nr (Y5 has one NR table)")
	if err := fs.Parse(args); err != nil {
		return nil, nil, false, false, err
	}
	if fs.NArg() != 0 {
		return nil, nil, false, false, fmt.Errorf("unexpected argument %q", fs.Arg(0))
	}
	normalize := func(mode, raw string) map[string]bool {
		out := map[string]bool{}
		for _, part := range strings.Split(raw, ",") {
			part = strings.ToUpper(strings.TrimSpace(part))
			if part == "" {
				continue
			}
			if mode == "4G" {
				part = "B" + strings.TrimPrefix(part, "B")
			} else {
				part = "N" + strings.TrimPrefix(strings.TrimPrefix(part, "N"), "B")
			}
			out[mode+":"+part] = true
		}
		return out
	}

	if *lteList != "" {
		lte = normalize("4G", *lteList)
		if len(lte) == 0 {
			return nil, nil, false, false, fmt.Errorf("refusing to set an empty LTE band list")
		}
		setLTE = true
	}

	if *nrList != "" || *saList != "" || *nsaList != "" {
		nr = map[string]bool{}
		for _, raw := range []string{*nrList, *saList, *nsaList} {
			for k := range normalize("5G", raw) {
				nr[k] = true
			}
		}
		if len(nr) == 0 {
			return nil, nil, false, false, fmt.Errorf("refusing to set an empty NR band list")
		}
		setNR = true
	}
	if !setLTE && !setNR {
		return nil, nil, false, false, fmt.Errorf("requires at least one of -lte, -sa, -nsa, -nr")
	}
	return lte, nr, setLTE, setNR, nil
}

// runBandsSet replaces the allow-list for each generation named on the
// command line. Unmentioned generations are left alone.
func runBandsSet(c *Client, cfg Config, g Globals, args []string) {
	lteWant, nrWant, setLTE, setNR, err := parseBandSetArgs(args)
	if err != nil {
		fail("bands set: %v", err)
	}
	rows, err := c.bandRows()
	if err != nil {
		fail("bands set: %v", err)
	}
	ops, err := planBandSet(cfg, rows, lteWant, nrWant, setLTE, setNR)
	if err != nil {
		fail("bands set: %v", err)
	}
	if len(ops) == 0 {
		fmt.Println("No changes required.")
		return
	}
	fmt.Println("Proposed changes:")
	for _, r := range ops {
		action := "Remove"
		if r.OperateType == "insert" {
			action = "Add"
		}
		fmt.Printf("  %s: %s %s\n", action, r.Mode, r.Band)
	}
	if !confirmChange(cfg, g, "bands set", true) {
		return
	}
	if _, err := c.request("POST", bandEP, map[string]any{"Items": ops}); err != nil {
		fail("bands set: %v", err)
	}
	fmt.Println("OK: bands set")
	fmt.Println("Change accepted; the modem may briefly reconnect.")
}

func runBandsCommand(c *Client, cfg Config, g Globals, args []string) {
	if len(args) < 2 {
		fail("bands requires show|allow|block|set")
	}
	switch args[1] {
	case "show":
		if len(args) != 2 {
			fail("bands show takes no additional arguments")
		}
		showBands(c, cfg, g)
	case "allow":
		runBandsChange(c, cfg, g, true, args[2:])
	case "block":
		runBandsChange(c, cfg, g, false, args[2:])
	case "set":
		runBandsSet(c, cfg, g, args[2:])
	default:
		fail("bands requires show|allow|block|set")
	}
}

// planBandSet computes the insert/delete operations that make the allow-list
// for each named generation exactly the wanted set.
func planBandSet(cfg Config, rows []BandRow, lteWant, nrWant map[string]bool, setLTE, setNR bool) ([]BandRow, error) {
	known := knownBands(cfg)
	present := map[string]bool{}
	for _, r := range rows {
		present[r.Mode+":"+r.Band] = true
	}
	var ops []BandRow
	var unknown error
	applyMode := func(mode string, want map[string]bool) {
		for k := range want {
			if strings.HasPrefix(k, mode+":") && !known[k] && unknown == nil {
				unknown = fmt.Errorf("unknown band %s (not in factory list)", strings.TrimPrefix(k, mode+":"))
			}
		}
		for k := range known {
			if !strings.HasPrefix(k, mode+":") {
				continue
			}
			band := strings.SplitN(k, ":", 2)[1]
			if want[k] && !present[k] {
				ops = append(ops, BandRow{Mode: mode, Band: band, OperateType: "insert"})
			}
			if !want[k] && present[k] {
				for _, r := range rows {
					if r.Mode == mode && r.Band == band {
						r.OperateType = "delete"
						ops = append(ops, r)
						break
					}
				}
			}
		}
	}
	if setLTE {
		applyMode("4G", lteWant)
	}
	if setNR {
		applyMode("5G", nrWant)
	}
	if unknown != nil {
		return nil, unknown
	}
	sort.Slice(ops, func(i, j int) bool {
		if ops[i].Mode != ops[j].Mode {
			return ops[i].Mode < ops[j].Mode
		}
		return bandNum(ops[i].Band) < bandNum(ops[j].Band)
	})
	return ops, nil
}
