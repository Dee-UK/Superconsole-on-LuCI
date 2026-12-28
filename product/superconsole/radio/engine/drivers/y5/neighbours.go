package y5

import (
	"bytes"
	_ "embed"
	"fmt"
	"os"
	"strconv"
	"strings"
	"text/tabwriter"
	"time"
)

// neighbourRow is one MIPC CELL_MEASUREMENT (0x044b) cell.
type neighbourRow struct {
	RAT    string `json:"rat"`
	Band   int    `json:"band"`
	BW     int    `json:"bw_mhz"`
	ARFCN  int    `json:"arfcn"`
	PCI    int    `json:"pci"`
	RSRP   int    `json:"rsrp_dbm"`
	RSRQ   int    `json:"rsrq_db"`
	SNR    int    `json:"snr_db"`
	CellID string `json:"cell_id"`
}

// mipcHelper is the on-modem MIPC neighbour helper (modem/mipc-neighbours.c,
// aarch64 musl, built by modem/build.sh) so y5ctl can stage it on the modem.
//
//go:embed mipc-neighbours.aarch64
var mipcHelper []byte

const mipcHelperTmp = "/tmp/mipc-neighbours"

// readMIPCNeighbours runs the on-device helper over SSH. A non-zero MIPC
// result with no cells means the modem has no neighbour measurements right
// now; that is returned as a note, not an error.
func readMIPCNeighbours(cfg Config) ([]neighbourRow, string, error) {
	// Native scans and neighbour reads share ttyCMIPC6. Hold the same lock
	// around even an older installed helper so it cannot consume scan replies.
	out, err := sshRemote(cfg, `command -v flock >/dev/null 2>&1 || { echo 'NO_SCAN_LOCK'; exit 0; }; (flock -n 9 || { echo 'SCAN_BUSY'; exit 0; }; if [ -x /usr/bin/mipc-neighbours ]; then /usr/bin/mipc-neighbours; elif [ -x `+mipcHelperTmp+` ]; then `+mipcHelperTmp+`; else echo 'MISSING_HELPER'; exit 3; fi) 9>/tmp/modemctl-network-scan.lock`)
	if strings.TrimSpace(out) == "SCAN_BUSY" {
		return nil, "Neighbour measurements paused while a network scan is running", nil
	}
	if strings.TrimSpace(out) == "NO_SCAN_LOCK" {
		return nil, "Neighbour measurements unavailable: modem has no scan-lock utility", nil
	}
	if strings.Contains(out, "MISSING_HELPER") || (err != nil && strings.Contains(err.Error(), "MISSING_HELPER")) {
		return nil, "", fmt.Errorf("mipc-neighbours helper not on modem (run: y5ctl neighbours install)")
	}
	if err != nil {
		return nil, "", err
	}
	rows := parseMIPCNeighbourOutput(out)
	note := ""
	if len(rows) == 0 {
		note = "Modem reports no neighbour measurements right now"
		for _, line := range strings.Split(out, "\n") {
			if f := strings.Fields(line); len(f) == 2 && f[0] == "result" && f[1] != "0" {
				note += " (MIPC 0x044b result " + f[1] + ")"
			}
		}
	}
	return rows, note, nil
}

// installMIPCHelper stages the embedded helper in /tmp on the modem (tmpfs:
// cleared by reboot; nothing is written to flash).
func installMIPCHelper(cfg Config) error {
	if _, err := sshExec(cfg, "cat > "+mipcHelperTmp+".new && chmod 755 "+mipcHelperTmp+".new && mv "+mipcHelperTmp+".new "+mipcHelperTmp,
		mipcHelper, 30*time.Second, true); err != nil {
		return err
	}
	got, err := devRead(cfg, mipcHelperTmp)
	if err != nil || !bytes.Equal(got, mipcHelper) {
		return fmt.Errorf("uploaded helper does not match")
	}
	return nil
}

func runNeighbours(cfg Config, g Globals, args []string) {
	if len(args) >= 2 && args[1] == "install" {
		if err := installMIPCHelper(cfg); err != nil {
			fail("neighbours install: %v", err)
		}
		fmt.Printf("Installed helper to %s on the modem (temporary: cleared on reboot)\n", mipcHelperTmp)
		return
	}
	if len(args) > 1 {
		fail("neighbours takes no arguments except 'install'")
	}
	rows, note, err := readMIPCNeighbours(cfg)
	if err != nil {
		fail("neighbours: %v", err)
	}
	if g.jsonOut {
		printJSON(map[string]any{"neighbours": rows, "note": note})
		return
	}
	showMIPCNeighbours(rows)
	if note != "" {
		fmt.Println(note + ".")
	}
}

func parseMIPCNeighbourOutput(out string) []neighbourRow {
	var rows []neighbourRow
	for _, line := range strings.Split(out, "\n") {
		line = strings.TrimSpace(line)
		if !strings.HasPrefix(line, "NBR ") {
			continue
		}
		fields := strings.Fields(line)
		// NBR RAT BAND BW ARFCN PCI RSRP RSRQ SNR CELL_ID
		if len(fields) < 10 {
			continue
		}
		band, _ := strconv.Atoi(fields[2])
		bw, _ := strconv.Atoi(fields[3])
		arfcn, _ := strconv.Atoi(fields[4])
		pci, _ := strconv.Atoi(fields[5])
		rsrp, _ := strconv.Atoi(fields[6])
		rsrq, _ := strconv.Atoi(fields[7])
		snr, _ := strconv.Atoi(fields[8])
		rows = append(rows, neighbourRow{
			RAT:    fields[1],
			Band:   band,
			BW:     bw,
			ARFCN:  arfcn,
			PCI:    pci,
			RSRP:   rsrp,
			RSRQ:   rsrq,
			SNR:    snr,
			CellID: fields[9],
		})
	}
	return rows
}

func showMIPCNeighbours(rows []neighbourRow) {
	if len(rows) == 0 {
		fmt.Println("No neighbour-cell data reported.")
		return
	}
	w := tabwriter.NewWriter(os.Stdout, 0, 2, 2, ' ', 0)
	fmt.Fprintln(w, "RAT\tBand\tBW\tARFCN\tPCI\tRSRP\tRSRQ\tSNR\tCell")
	fmt.Fprintln(w, "---\t----\t--\t-----\t---\t----\t----\t---\t----")
	for _, row := range rows {
		prefix := "B"
		if row.RAT == "NR" {
			prefix = "N"
		}
		band := "-"
		if row.Band > 0 {
			band = fmt.Sprintf("%s%d", prefix, row.Band)
		}
		fmt.Fprintf(w, "%s\t%s\t%d\t%d\t%d\t%d\t%d\t%d\t%s\n",
			row.RAT, band, row.BW, row.ARFCN, row.PCI, row.RSRP, row.RSRQ, row.SNR, row.CellID)
	}
	w.Flush()
}
