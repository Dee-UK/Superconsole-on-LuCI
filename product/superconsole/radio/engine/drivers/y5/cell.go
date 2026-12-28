package y5

import (
	"encoding/json"
	"fmt"
	"strconv"
	"strings"
	"time"
)

func cellSnapshot(c *Client) (string, []CellRow, error) {
	cfg, err := c.getMap(cellConfigEP)
	if err != nil {
		return "", nil, err
	}
	env, err := c.request("GET", cellListEP, nil)
	if err != nil {
		return "", nil, err
	}
	var data struct {
		Items []CellRow `json:"Items"`
	}
	if err := json.Unmarshal(env.Data, &data); err != nil {
		return "", nil, err
	}
	return field(cfg, "Config"), data.Items, nil
}

func cellIdentity(row CellRow) string {
	return row.Mode + ":" + row.Band + ":" + row.Earfcn + ":" + row.PCI
}

func parseCell(mode, rawBand, earfcn, pci string) (CellRow, error) {
	mode = strings.ToUpper(strings.TrimSpace(mode))
	switch mode {
	case "LTE", "4G":
		mode = "4G"
	case "NR", "5G":
		mode = "5G"
	default:
		return CellRow{}, fmt.Errorf("cell mode must be lte/4G or nr/5G")
	}
	b := strings.ToUpper(strings.TrimSpace(rawBand))
	prefix := "B"
	if mode == "5G" {
		prefix = "N"
	}
	if !strings.HasPrefix(b, prefix) {
		if _, err := strconv.Atoi(b); err == nil {
			b = prefix + b
		} else {
			return CellRow{}, fmt.Errorf("%s cell requires a %s-prefixed band", mode, prefix)
		}
	}
	if _, err := strconv.Atoi(strings.TrimPrefix(b, prefix)); err != nil {
		return CellRow{}, fmt.Errorf("invalid band %q", rawBand)
	}
	channel, err := strconv.Atoi(earfcn)
	if err != nil || channel < 0 {
		return CellRow{}, fmt.Errorf("EARFCN/NARFCN must be a non-negative integer")
	}
	physical, err := strconv.Atoi(pci)
	if err != nil || physical < 0 {
		return CellRow{}, fmt.Errorf("PCI must be a non-negative integer")
	}
	limit := 503
	if mode == "5G" {
		limit = 1007
	}
	if physical > limit {
		return CellRow{}, fmt.Errorf("%s PCI must be between 0 and %d", mode, limit)
	}
	return CellRow{Mode: mode, Band: b, Earfcn: strconv.Itoa(channel), PCI: strconv.Itoa(physical)}, nil
}

func setCellConfig(c *Client, value string) error {
	_, err := c.request("POST", cellConfigEP, map[string]any{"Config": value})
	return err
}

func deleteCellRows(c *Client, rows []CellRow) error {
	items := make([]CellRow, len(rows))
	copy(items, rows)
	for i := range items {
		items[i].OperateType = "delete"
	}
	_, err := c.request("DELETE", cellListEP, map[string]any{"Items": items})
	return err
}

func insertCellRow(c *Client, row CellRow) error {
	row.IndexID = ""
	row.Priority = ""
	row.OperateType = "insert"
	_, err := c.request("POST", cellListEP, map[string]any{"Items": []CellRow{row}})
	return err
}

func waitCellState(c *Client, expectedConfig string, expected *CellRow) error {
	var last error
	for attempt := 0; attempt < 10; attempt++ {
		config, rows, err := cellSnapshot(c)
		if err == nil {
			if expected == nil && config == expectedConfig && len(rows) == 0 {
				return nil
			}
			if expected != nil && config == expectedConfig && len(rows) == 1 && cellIdentity(rows[0]) == cellIdentity(*expected) {
				return nil
			}
			last = fmt.Errorf("router reports selection %s with %d preferred row(s)", config, len(rows))
		} else {
			last = err
		}
		time.Sleep(500 * time.Millisecond)
	}
	return fmt.Errorf("cell-lock change was not verified: %w", last)
}

func applyCellAdd(c *Client, target CellRow) error {
	config, existing, err := cellSnapshot(c)
	if err != nil {
		return err
	}
	if config == "PreferredListing" && len(existing) == 1 && cellIdentity(existing[0]) == cellIdentity(target) {
		return nil
	}
	if config != "AutoSelect" {
		if err = setCellConfig(c, "AutoSelect"); err != nil {
			return fmt.Errorf("could not restore automatic selection before replacement: %w", err)
		}
	}
	if len(existing) > 0 {
		if err = deleteCellRows(c, existing); err != nil {
			return fmt.Errorf("could not remove previous preferred cell: %w", err)
		}
	}
	if err = insertCellRow(c, target); err != nil {
		return fmt.Errorf("could not insert preferred cell: %w", err)
	}
	if err = setCellConfig(c, "PreferredListing"); err != nil {
		return fmt.Errorf("cell was stored but Preferred Listing could not be enabled: %w", err)
	}
	return waitCellState(c, "PreferredListing", &target)
}

func applyCellRemove(c *Client) error {
	config, existing, err := cellSnapshot(c)
	if err != nil {
		return err
	}
	if config == "AutoSelect" && len(existing) == 0 {
		return nil
	}
	if config != "AutoSelect" {
		if err = setCellConfig(c, "AutoSelect"); err != nil {
			return fmt.Errorf("could not restore automatic selection: %w", err)
		}
	}
	if len(existing) > 0 {
		if err = deleteCellRows(c, existing); err != nil {
			return fmt.Errorf("automatic selection is active, but the stored cell could not be removed: %w", err)
		}
	}
	return waitCellState(c, "AutoSelect", nil)
}

func printCellState(config string, rows []CellRow) {
	label := config
	if config == "AutoSelect" {
		label = "Auto Select"
	}
	if config == "PreferredListing" {
		label = "Preferred Listing"
	}
	fmt.Printf("Cell selection: %s\n", label)
	if len(rows) == 0 {
		fmt.Println("No preferred cell configured.")
		return
	}
	var table [][]string
	for _, row := range rows {
		table = append(table, []string{row.Mode, row.Band, row.Earfcn, row.PCI})
	}
	fmt.Println()
	printTable([]string{"Mode", "Band", "EARFCN/NARFCN", "PCI"}, table)
}

func runCellScan(c *Client, g Globals) {
	items, err := c.getItems(cellSortedEP)
	if err != nil {
		fail("cell scan: %v", err)
	}
	if g.jsonOut {
		printJSON(items)
		return
	}
	var rows [][]string
	for _, r := range items {
		rows = append(rows, []string{
			field(r, "NetworkMode", "Type"),
			bandLabel(field(r, "NetworkMode", "Type"), field(r, "BandId", "Band")),
			field(r, "Earfcn", "EARFCN", "NARFCN", "ARFCN"),
			field(r, "PCI"),
			field(r, "RSRP", "SSB_RSRP"),
			field(r, "RSRQ", "SSB_RSRQ"),
		})
	}
	printTable([]string{"Mode", "Band", "EARFCN/NARFCN", "PCI", "RSRP", "RSRQ"}, rows)
}

func runCellShow(c *Client, g Globals) {
	config, rows, err := cellSnapshot(c)
	if err != nil {
		fail("cell show: %v", err)
	}
	if g.jsonOut {
		printJSON(map[string]any{"Config": config, "Items": rows})
		return
	}
	printCellState(config, rows)
}

func lteBandForEARFCN(raw string) string {
	n, err := strconv.Atoi(strings.TrimSpace(raw))
	if err != nil {
		return ""
	}
	for _, r := range []struct {
		lo, hi int
		band   string
	}{
		{0, 599, "1"}, {600, 1199, "2"}, {1200, 1949, "3"}, {2400, 2649, "5"},
		{2750, 3449, "7"}, {3450, 3799, "8"}, {6150, 6449, "20"},
		{9210, 9659, "28"}, {9920, 10359, "32"}, {37750, 38249, "38"},
		{38650, 39649, "40"}, {39650, 41589, "41"},
		{41590, 43589, "42"}, {43590, 45589, "43"},
	} {
		if n >= r.lo && n <= r.hi {
			return r.band
		}
	}
	return ""
}

func runCellLock(c *Client, cfg Config, g Globals, args []string) {
	// Match mc7510ctl: LTE needs PCI+EARFCN (band inferred); NR needs BAND.
	// Optional LTE form still accepts an explicit BAND if given.
	// args is already ["lock", "lte|nr", ...].
	if len(args) < 4 {
		fail("use: cell lock lte PCI EARFCN [BAND], or cell lock nr PCI ARFCN BAND")
	}
	mode := args[1]
	pci, channel := args[2], args[3]
	band := ""
	switch {
	case len(args) == 5:
		band = args[4]
	case len(args) == 4 && strings.EqualFold(mode, "lte"):
		inferred := lteBandForEARFCN(channel)
		if inferred == "" {
			fail("could not infer LTE band from EARFCN %s; pass BAND explicitly", channel)
		}
		band = "B" + inferred
	case len(args) == 4 && strings.EqualFold(mode, "nr"):
		fail("NR cell lock requires BAND: cell lock nr PCI ARFCN BAND")
	default:
		fail("use: cell lock lte PCI EARFCN [BAND], or cell lock nr PCI ARFCN BAND")
	}
	target, err := parseCell(mode, band, channel, pci)
	if err != nil {
		fail("%v", err)
	}
	config, existing, err := cellSnapshot(c)
	if err != nil {
		fail("cell lock: %v", err)
	}
	if config == "PreferredListing" && len(existing) == 1 && cellIdentity(existing[0]) == cellIdentity(target) {
		fmt.Println("That cell is already selected. No changes required.")
		return
	}
	fmt.Println("Proposed cell selection:")
	fmt.Printf("  %s %s  EARFCN/NARFCN %s  PCI %s\n", target.Mode, target.Band, target.Earfcn, target.PCI)
	if len(existing) > 0 {
		fmt.Printf("  Replace %d existing preferred cell row(s)\n", len(existing))
	}
	if !confirmChange(cfg, g, "Set preferred cell", true) {
		return
	}
	if err := applyCellAdd(c, target); err != nil {
		fail("%v. Inspect 'cell show' before retrying", err)
	}
	fmt.Println("OK: preferred cell selected and verified")
}

// runCellReset restores automatic cell selection only. Band allow/block
// tables are a separate API and are never touched here.
func runCellReset(c *Client, cfg Config, g Globals) {
	config, existing, err := cellSnapshot(c)
	if err != nil {
		fail("cell reset: %v", err)
	}
	if config == "AutoSelect" && len(existing) == 0 {
		fmt.Println("Cell selection is already automatic. No changes required.")
		return
	}
	fmt.Println("Proposed cell selection:\n  Restore automatic cell selection (bands unchanged)")
	if len(existing) > 0 {
		fmt.Printf("  Remove %d stored preferred cell row(s)\n", len(existing))
	}
	if !confirmChange(cfg, g, "Reset cell selection (bands unchanged)", true) {
		return
	}
	if err := applyCellRemove(c); err != nil {
		fail("%v. Inspect 'cell show' before retrying", err)
	}
	fmt.Println("OK: automatic cell selection restored and verified (bands unchanged)")
}

func runCellCommand(c *Client, cfg Config, g Globals, args []string) {
	if len(args) < 2 {
		fail("cell requires show|scan|lock|reset")
	}
	switch args[1] {
	case "show":
		if len(args) != 2 {
			fail("cell show takes no additional arguments")
		}
		runCellShow(c, g)
	case "scan":
		runCellScan(c, g)
	case "lock":
		runCellLock(c, cfg, g, args[1:])
	case "lock-list":
		runCellLockList(cfg, g, args)
	case "reset":
		if len(args) != 2 {
			fail("cell reset takes no additional arguments")
		}
		runCellReset(c, cfg, g)
	default:
		fail("cell requires show|scan|lock|lock-list|reset")
	}
}
