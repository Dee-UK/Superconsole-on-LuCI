//go:build operatortool

package mc7510

import (
	"errors"
	"fmt"
	"modemctl/core"
	"os"
	"strconv"
	"strings"
	"text/tabwriter"
)

// runCellLock handles `cell lock lte PCI EARFCN` and `cell lock nr PCI
// ARFCN BAND`.
func runCellLock(c *Client, cfg Config, g Globals, args []string) {
	req := core.CellLockReq{}
	if len(args) >= 5 {
		req.Slot, req.PCI, req.Channel = strings.ToLower(args[2]), args[3], args[4]
		if req.Slot == "nr" {
			req.Slot = "nr-nsa"
		}
	}
	if req.Slot == "lte" && len(args) == 5 {
	} else if (req.Slot == "nr-nsa" || req.Slot == "nr-sa") && len(args) == 6 {
		if req.Slot == "nr-sa" {
			req.SCS = args[5]
		} else {
			req.Band = args[5]
		}
	} else {
		fail("cell lock requires lte PCI EARFCN, nr-nsa PCI ARFCN BAND, or nr-sa PCI ARFCN SCS")
		return
	}
	spec, desc, err := cellLockSpec(req)
	if err != nil {
		fail("%v", err)
		return
	}
	confirmAndRun(c, cfg, g, spec, desc, true)
}

// runCellReset clears LTE/NSA/SA cell locks only. It deliberately does NOT
// call nwinfo_reset_band_cell_setting — that firmware method also wipes band
// allowlists. Empty whitelist values (0,0 / 0,0,0) are the product's unlocked
// form already shown by nwinfo_get_netinfo when no cell lock is active.
func runCellReset(c *Client, cfg Config, g Globals) {
	prompt := "Clear cell locks on " + cfg.Router + " (bands unchanged; this will reconnect the ODU)?"
	if !confirm(prompt, g.yes) {
		fmt.Fprintln(os.Stderr, "cancelled")
		return
	}
	steps := []struct {
		spec callSpec
		desc string
	}{
		{
			callSpec{"zte_nwinfo_api", "nwinfo_lock_lte_cell", map[string]any{"lock_lte_pci": "0", "lock_lte_earfcn": "0"}},
			"Clear LTE cell lock",
		},
		{
			callSpec{"zte_nwinfo_api", "nwinfo_lock_nr_cell", map[string]any{"lock_nr_pci": "0", "lock_nr_earfcn": "0", "lock_nr_cell_band": "0"}},
			"Clear NSA-NR cell lock",
		},
		{
			callSpec{"zte_nwinfo_api", "nwinfo_set_sa_celllock", map[string]any{"PCI": "0", "Arfcn": "0", "SCS": "0"}},
			"Clear SA cell lock",
		},
	}
	var last map[string]any
	for _, step := range steps {
		result, err := executeChange(c, cfg, g, step.spec)
		if err != nil {
			fail("%s: %v", step.desc, err)
		}
		last = result
	}
	if g.jsonOut {
		printJSON(last)
		return
	}
	fmt.Println("OK: Cleared cell locks (bands unchanged)")
}

func printCells(network map[string]any) {
	w := tabwriter.NewWriter(os.Stdout, 0, 4, 2, ' ', 0)
	pair(w, "LTE lock", first(network, "lock_lte_cell"))
	pair(w, "NR lock", first(network, "lock_nr_cell"))
	pair(w, "LTE neighbours", first(network, "lte_neighbor_cell"))
	pair(w, "NR neighbours", first(network, "nr_neighbor_cell"))
	pair(w, "Serving LTE", fmt.Sprintf("EARFCN %s, PCI %s, cell %s", first(network, "wan_active_channel"), first(network, "lte_pci"), formatCellID(first(network, "cell_id"))))
	pair(w, "Serving NR", fmt.Sprintf("ARFCN %s, PCI %s, cell %s", first(network, "nr5g_action_channel"), first(network, "nr5g_pci"), formatCellID(first(network, "nr5g_cell_id"))))
	w.Flush()
}

type lteNeighbour struct {
	RAT       string `json:"rat"`
	Band      string `json:"band"`
	EARFCN    string `json:"earfcn"`
	Frequency string `json:"frequency_mhz,omitempty"`
	PCI       string `json:"pci"`
	RSRP      string `json:"rsrp_dbm,omitempty"`
	RSRQ      string `json:"rsrq_db,omitempty"`
	RSSI      string `json:"rssi_dbm,omitempty"`
	Serving   bool   `json:"serving"`
}

func parseLTENeighbours(network map[string]any) []lteNeighbour {
	servingEARFCN := first(network, "wan_active_channel")
	servingPCI := first(network, "lte_pci")
	rows := make([]lteNeighbour, 0)
	for _, record := range splitRecords(first(network, "lte_neighbor_cell")) {
		fields := splitCSV(record)
		if len(fields) < 2 {
			continue
		}
		// MC7510 B04 reports each neighbour as PCI,EARFCN. It does not include
		// neighbour signal metrics in this response.
		pci, earfcn := fields[0], fields[1]
		band := lteBandForEARFCN(earfcn)
		frequency, _ := lteFrequencies(band, earfcn)
		rows = append(rows, lteNeighbour{
			RAT: "LTE", Band: band, EARFCN: earfcn, Frequency: frequency, PCI: pci,
			Serving: earfcn == servingEARFCN && pci == servingPCI,
		})
	}
	return rows
}

func parseNRNeighbours(network map[string]any) []lteNeighbour {
	servingARFCN := first(network, "nr5g_action_channel")
	servingPCI := first(network, "nr5g_pci")
	servingBand := strings.TrimPrefix(strings.ToUpper(first(network, "nr5g_action_band")), "N")
	rows := make([]lteNeighbour, 0)
	for _, record := range splitRecords(first(network, "nr_neighbor_cell")) {
		fields := splitCSV(record)
		if len(fields) < 2 {
			continue
		}
		pci, arfcn := fields[0], fields[1]
		band := ""
		// The public neighbour tuple omits the NR band. Reuse the serving band
		// only for the same ARFCN range; otherwise leave it unknown rather than
		// guessing across overlapping NR bands such as N77/N78.
		if servingBand != "" && nrARFCNFitsBand(arfcn, servingBand) {
			band = servingBand
		}
		rows = append(rows, lteNeighbour{
			RAT: "NR", Band: band, EARFCN: arfcn, Frequency: nrFrequency(arfcn), PCI: pci,
			Serving: arfcn == servingARFCN && pci == servingPCI,
		})
	}
	return rows
}

func nrARFCNFitsBand(arfcn, band string) bool {
	n, err := strconv.Atoi(arfcn)
	if err != nil {
		return false
	}
	// Only ranges needed by the MC7510's observed European deployment are
	// asserted here. Overlapping bands intentionally remain context-dependent.
	switch band {
	case "77":
		return n >= 620000 && n <= 680000
	case "78":
		return n >= 620000 && n <= 653333
	default:
		return false
	}
}

func parseNeighbours(network map[string]any) []lteNeighbour {
	rows := parseLTENeighbours(network)
	return append(rows, parseNRNeighbours(network)...)
}

func showNeighbours(network map[string]any) {
	rows := parseNeighbours(network)
	if len(rows) == 0 {
		fmt.Println("No neighbour-cell data reported.")
		return
	}
	w := tabwriter.NewWriter(os.Stdout, 0, 2, 2, ' ', 0)
	fmt.Fprintln(w, "RAT\tBand\tChannel\tFreq\tPCI\tRSRP\tRSRQ\tRSSI\tServing")
	fmt.Fprintln(w, "---\t----\t-------\t----\t---\t----\t----\t----\t-------")
	for _, row := range rows {
		frequency := "-"
		if row.Frequency != "" {
			if row.RAT == "NR" {
				frequency = row.Frequency + " MHz SSB"
			} else {
				frequency = row.Frequency + " MHz ctr"
			}
		}
		band := "-"
		if row.Band != "" {
			band = ratPrefix(row.RAT) + row.Band
		}
		channel := row.EARFCN
		if row.RAT == "NR" {
			channel = "SSB " + row.EARFCN
		} else if row.RAT == "LTE" {
			channel = "EARFCN " + row.EARFCN
		}
		fmt.Fprintf(w, "%s\t%s\t%s\t%s\t%s\t-\t-\t-\t%s\n",
			row.RAT, band, channel, frequency, row.PCI, yesNo(row.Serving))
	}
	w.Flush()
}

func cellNumber(name, value string, min, max int) error {
	if value == "" {
		return fmt.Errorf("%s is required", name)
	}
	for _, c := range value {
		if c < '0' || c > '9' {
			return fmt.Errorf("%s must contain decimal digits only", name)
		}
	}
	n, err := strconv.Atoi(value)
	if err != nil || n < min || n > max {
		return fmt.Errorf("%s must be between %d and %d", name, min, max)
	}
	return nil
}
func cellLockSpec(req core.CellLockReq) (callSpec, string, error) {
	pci, ch := strings.TrimSpace(req.PCI), strings.TrimSpace(req.Channel)
	maxPCI, maxChannel := 1007, 3279165
	if req.Slot == "lte" {
		maxPCI, maxChannel = 503, 262143
	}
	if err := cellNumber("PCI", pci, 0, maxPCI); err != nil {
		return callSpec{}, "", err
	}
	if err := cellNumber("channel", ch, 0, maxChannel); err != nil {
		return callSpec{}, "", err
	}
	if pci == "0" && ch == "0" {
		return callSpec{}, "", errors.New("use Clear to remove a cell lock")
	}
	nrBand := func() (string, error) {
		b := strings.TrimPrefix(strings.TrimPrefix(strings.ToUpper(strings.TrimSpace(req.Band)), "N"), "B")
		if err := cellNumber("NR band", b, 1, 1024); err != nil {
			return "", errors.New("this lock requires a band, e.g. N78")
		}
		return b, nil
	}
	var spec callSpec
	var desc string
	switch req.Slot {
	case "lte":
		spec = callSpec{"zte_nwinfo_api", "nwinfo_lock_lte_cell", map[string]any{"lock_lte_pci": pci, "lock_lte_earfcn": ch}}
		desc = fmt.Sprintf("Locked 4G LTE to EARFCN %s PCI %s", ch, pci)
	case "nr-nsa":
		band, err := nrBand()
		if err != nil {
			return callSpec{}, "", err
		}
		spec = callSpec{"zte_nwinfo_api", "nwinfo_lock_nr_cell", map[string]any{"lock_nr_pci": pci, "lock_nr_earfcn": ch, "lock_nr_cell_band": band}}
		desc = fmt.Sprintf("Locked 5G NSA to N%s ARFCN %s PCI %s", band, ch, pci)
	case "nr-sa":
		scs := strings.TrimSpace(req.SCS)
		if scs != "15" && scs != "30" && scs != "60" && scs != "120" {
			return callSpec{}, "", errors.New("5G SA lock needs a subcarrier spacing (SCS)")
		}
		spec = callSpec{"zte_nwinfo_api", "nwinfo_set_sa_celllock", map[string]any{"PCI": pci, "Arfcn": ch, "SCS": scs}}
		desc = fmt.Sprintf("Locked 5G SA to ARFCN %s PCI %s SCS %s", ch, pci, scs)
	default:
		return callSpec{}, "", fmt.Errorf("unknown lock type %q", req.Slot)
	}
	return spec, desc, nil
}
