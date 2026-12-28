package y5

import (
	"fmt"
	"modemctl/mtkphy"
	"os"
	"strconv"
	"strings"
	"text/tabwriter"
	"time"
)

type carrierMeasurementDetailV3 = mtkphy.MeasurementDetail
type carrierMeasurementReportV3 = mtkphy.MeasurementReport

var parseCarrierMeasurementReportV3 = mtkphy.ParseLegacyMeasurementReport
var relabelCarrierMeasurementsV3 = mtkphy.RelabelMeasurements

func measurementForRoleV3(ms []carrierMeasurementDetailV3, role string) *carrierMeasurementDetailV3 {
	for i := range ms {
		if ms[i].Role == role {
			return &ms[i]
		}
	}
	return nil
}
func ratPrefix(rat string) string {
	if rat == "NR" {
		return "N"
	}
	return "B"
}

func carrierLabel(role string) string {
	if idx := strings.Index(role, "_SCC"); idx >= 0 {
		return "SCC" + role[idx+len("_SCC"):]
	}
	return "PCC"
}

var nrTDDBands = map[int]bool{41: true, 48: true, 77: true, 78: true, 79: true, 90: true, 96: true, 259: true}

func carrierFrequencies(carrier carrierDetail) (dl, ul string) {
	if carrier.RAT == "NR" {
		dl = nrFrequency(strconv.Itoa(carrier.ARFCN))
		if nrTDDBands[carrier.Band] {
			ul = dl
		}
		return dl, ul
	}
	return lteFrequencies(strconv.Itoa(carrier.Band), strconv.Itoa(carrier.ARFCN))
}

func freqDisplay(v string) string {
	if v == "" {
		return "-"
	}
	return v + "MHz"
}

func pathsForRole(paths []rxPathDetail, role string) []rxPathDetail {
	var out []rxPathDetail
	for _, p := range paths {
		if p.Role == role {
			out = append(out, p)
		}
	}
	return out
}

func printCarrierPathsV3(paths []rxPathDetail, isNR bool) {
	w := tabwriter.NewWriter(os.Stdout, 0, 4, 2, ' ', 0)
	if isNR {
		fmt.Fprintln(w, "Path\tRSRP-A dBm\tRSRP-B dBm\tRSSI dBm\tRSRQ dB\tSNR dB")
	} else {
		fmt.Fprintln(w, "Path\tRSRP dBm\tRSSI dBm\tRSRQ dB\tSNR dB")
	}
	if len(paths) == 0 {
		if isNR {
			fmt.Fprintln(w, "-\t-\t-\t-\t-\t-")
		} else {
			fmt.Fprintln(w, "-\t-\t-\t-\t-")
		}
	}
	for _, p := range paths {
		if isNR {
			fmt.Fprintf(w, "%d\t%s\t%s\t%s\t%s\t%s\n", p.RX,
				displayIntMetric(p.RSRPDBm), displayIntMetric(p.RSRPOptionalDBm),
				displayIntMetric(p.RSSIDBm), displayIntMetric(p.RSRQDB), displayIntMetric(p.SNRDB))
		} else {
			fmt.Fprintf(w, "%d\t%s\t%s\t%s\t%s\n", p.RX,
				displayIntMetric(p.RSRPDBm), displayIntMetric(p.RSSIDBm),
				displayIntMetric(p.RSRQDB), displayIntMetric(p.SNRDB))
		}
	}
	w.Flush()
}

func displayIntMetric(v *int) string {
	if v == nil {
		return "-"
	}
	switch *v {
	case -19, -20, -255, -140, -145:
		return "-"
	}
	return strconv.Itoa(*v)
}

func displayFloatMetric(v *float64, suffix string) string {
	if v == nil {
		return "-"
	}
	// Same sentinels as blankRadioMetric in util.go.
	switch *v {
	case -19.5, -19.0, -20, -255, -140, -145:
		return "-"
	}
	return fmt.Sprintf("%g%s", *v, suffix)
}

func printCarrierSection(title string, carriers []carrierDetail, paths []rxPathDetail, measurements []carrierMeasurementDetailV3) {
	if len(carriers) == 0 {
		return
	}
	fmt.Println(title)
	fmt.Println(strings.Repeat("-", len(title)))
	for _, carrier := range carriers {
		printCarrierDetailBlock(carrier, pathsForRole(paths, carrier.Role), measurementForRoleV3(measurements, carrier.Role))
	}
}

func printCarrierDetailBlock(carrier carrierDetail, paths []rxPathDetail, measurement *carrierMeasurementDetailV3) {
	fmt.Printf("++%s++\n", carrierLabel(carrier.Role))
	fmt.Printf("%s%d  %s  ARFCN %d  PCI %d", ratPrefix(carrier.RAT), carrier.Band,
		carrierBandwidth(carrier.DLBandwidthMHz, carrier.DLBandwidthCode), carrier.ARFCN, carrier.PCI)
	if measurement != nil && measurement.Rank != nil {
		fmt.Printf("   Rank: %d", *measurement.Rank)
	}
	if measurement != nil && measurement.PathLossDB != nil {
		fmt.Printf("   DL Path Loss: %d dB", *measurement.PathLossDB)
	}
	fmt.Println()
	fmt.Println()

	fmt.Println("-- Carrier measurements --")
	if measurement == nil {
		fmt.Println("No carrier measurement data reported.")
	} else {
		fmt.Printf("RSRP: %s   RSRQ: %s   SINR: %s   RSSI: %s\n",
			displayFloatMetric(measurement.RSRPDBm, " dBm"),
			displayFloatMetric(measurement.RSRQDB, " dB"),
			displayFloatMetric(measurement.SINRDB, " dB"),
			displayFloatMetric(measurement.RSSIDBm, " dBm"))
		if carrier.RAT == "NR" {
			fmt.Printf("TRS RSRP average (raw): %s   TRS SNR average (raw): %s\n",
				displayIntMetric(measurement.TRSRSRPAverage),
				displayIntMetric(measurement.TRSSNRAverage))
		}
	}
	fmt.Println()

	dl, ul := carrierFrequencies(carrier)
	w := tabwriter.NewWriter(os.Stdout, 0, 2, 2, ' ', 0)
	fmt.Fprintln(w, "Dir\tFrequency\tSched\tMod\tPRB\tMCS\tPower\tPUSCH\tTBS\tRate")
	fmt.Fprintln(w, "---\t---------\t-----\t-------\t---\t---\t-------\t-------\t----\t---------")
	fmt.Fprintf(w, "DL\t%s\t%s\t%s\t%s\t%s\t-\t-\t%s\t%s\n",
		freqDisplay(dl), carrierValue(carrier.DLLayers), carrier.DLModulation,
		carrierValue(carrier.DLPRB), carrierValue(carrier.DLMCS), carrierValue(carrier.DLTBS), carrierRate(carrier.DLMbps))
	fmt.Fprintf(w, "UL\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n",
		freqDisplay(ul), carrierValue(carrier.ULLayers), carrier.ULModulation,
		carrierValue(carrier.ULPRB), carrierValue(carrier.ULMCS),
		carrierPower(carrier.PowerDBm), carrierPower(carrier.PUSCHPowerDBm),
		carrierValue(carrier.ULTBS), carrierRate(carrier.ULMbps))
	w.Flush()
	fmt.Println()
	fmt.Println("-- RX Paths --")
	printCarrierPathsV3(paths, carrier.RAT == "NR")
	fmt.Println()
}

func lteFrequencies(band, earfcn string) (string, string) {
	n, err := strconv.Atoi(earfcn)
	if err != nil {
		return "", ""
	}
	type def struct {
		dl, first, ul float64
		sdl           bool
	}
	d := map[string]def{
		"1": {2110, 0, 1920, false}, "2": {1930, 600, 1850, false}, "3": {1805, 1200, 1710, false},
		"5": {869, 2400, 824, false}, "7": {2620, 2750, 2500, false}, "8": {925, 3450, 880, false},
		"20": {791, 6150, 832, false}, "28": {758, 9210, 703, false}, "32": {1452, 9920, 0, true},
		"38": {2570, 37750, 2570, false}, "40": {2300, 38650, 2300, false}, "41": {2496, 39650, 2496, false},
		"42": {3400, 41590, 3400, false}, "43": {3600, 43590, 3600, false},
	}[band]
	if d.dl == 0 {
		return "", ""
	}
	dl := d.dl + .1*(float64(n)-d.first)
	if d.sdl {
		return fmt.Sprintf("%.1f", dl), ""
	}
	return fmt.Sprintf("%.1f", dl), fmt.Sprintf("%.1f", d.ul+.1*(float64(n)-d.first))
}

func nrFrequency(arfcn string) string {
	n, err := strconv.Atoi(arfcn)
	if err != nil {
		return ""
	}
	if n <= 599999 {
		return fmt.Sprintf("%.3f", .005*float64(n))
	}
	if n <= 2016666 {
		return fmt.Sprintf("%.3f", 3000+.015*float64(n-600000))
	}
	return fmt.Sprintf("%.3f", 24250+.06*float64(n-2016667))
}

func splitEDMFAPPBatch(out string) (carriers, rx, measurements string, err error) {
	parts := strings.Split(out, "__Y5CTL_SEP__")
	if len(parts) != 3 {
		return "", "", "", fmt.Errorf("expected 3 EDMFAPP responses, got %d", len(parts))
	}
	return strings.TrimSpace(parts[0]), strings.TrimSpace(parts[1]), strings.TrimSpace(parts[2]), nil
}

// Read through the shared bounded ATCI transport, without a device helper.
func readEDMFAPPBatch(cfg Config) (carriers, rx, measurements string, err error) {
	carriers, err = sshAT(cfg, "AT+EDMFAPP=6,4")
	if err != nil {
		return
	}
	rx, err = sshAT(cfg, "AT+EDMFAPP=6,9")
	if err != nil {
		return
	}
	measurements, err = sshAT(cfg, "AT+EDMFAPP=6,10")
	return
}

func connectionModeLabel(hasLTE, hasNR bool) string {
	switch {
	case hasNR && hasLTE:
		return "NSA"
	case hasNR && !hasLTE:
		return "SA"
	case hasLTE:
		return "LTE"
	default:
		return "-"
	}
}

func printConnectedMastFromPrimary(primary map[string]any, hasLTE, hasNR bool) {
	item4, _ := primary["Item4G"].(map[string]any)
	item5, _ := primary["Item5G"].(map[string]any)
	src := item4
	towerKey, cellKey := "eNodeB_ID", "ECI"
	if hasNR && !hasLTE {
		src = item5
		towerKey, cellKey = "gNodeB_ID", "NCI"
	} else if hasNR && field(item5, "Active_Band") != "-" {
		// NSA: keep LTE mast identity; note NR is active via mode label.
		src = item4
	}
	if src == nil {
		src = map[string]any{}
	}
	fmt.Printf("Connection Mode %s  Tower %s  TAC %s  PLMN %s  %s %s\n",
		connectionModeLabel(hasLTE, hasNR),
		field(src, towerKey),
		field(src, "TAC"),
		field(src, "PLMN"),
		cellKey,
		field(src, cellKey),
	)
}

// statusFull is the decoded AT+EDMFAPP carrier/RX/measurement detail plus
// MIPC neighbours, shared by 'status full' and the GUI.
type statusFull struct {
	Primary         map[string]any             `json:"primary"`
	Carriers        carrierReport              `json:"carriers"`
	AntennaStats    rxPathReport               `json:"antenna_stats"`
	Measurements    carrierMeasurementReportV3 `json:"measurements"`
	Neighbours      []neighbourRow             `json:"neighbours"`
	NeighboursError string                     `json:"neighbours_error,omitempty"`
	NeighboursNote  string                     `json:"neighbours_note,omitempty"`
	CarriersSource  string                     `json:"carriers_source,omitempty"`
}

// collectStatusFull reads AT+EDMFAPP=6,4 / 6,9 / 6,10 via SSH ATCI and the
// on-modem neighbour helper.
func collectStatusFull(cfg Config, primary map[string]any) (statusFull, error) {
	out := statusFull{Primary: primary}
	raw4, raw9, raw10, err := readEDMFAPPBatch(cfg)
	if err != nil {
		return out, err
	}
	carrierReport, err := parseCarrierReport(raw4)
	if err != nil {
		return out, fmt.Errorf("decode carriers: %w", err)
	}
	// 6,4 often returns only "+EDMFAPP: 6,4,255,0,0" while 6,9/6,10 still
	// have the serving cell. Retry a few times, then fall back to primary.
	if len(carrierReport.Carriers) == 0 {
		for attempt := 0; attempt < 3 && len(carrierReport.Carriers) == 0; attempt++ {
			time.Sleep(400 * time.Millisecond)
			retry, err := sshAT(cfg, "AT+EDMFAPP=6,4")
			if err != nil {
				break
			}
			carrierReport, err = parseCarrierReport(retry)
			if err != nil {
				return out, fmt.Errorf("decode carriers: %w", err)
			}
		}
	}
	rxReport, err := parseRXPathReport(raw9)
	if err != nil {
		return out, fmt.Errorf("decode RX paths: %w", err)
	}
	measurementReport, err := parseCarrierMeasurementReportV3(raw10)
	if err != nil {
		return out, fmt.Errorf("decode measurements: %w", err)
	}
	if len(carrierReport.Carriers) == 0 {
		carrierReport.Carriers = carriersFromPrimary(primary)
		if len(carrierReport.Carriers) > 0 {
			out.CarriersSource = "primary_fallback"
		}
	}
	canon := canonicalRoleMap(carrierReport)
	relabelRXPaths(&rxReport, canon)
	relabelCarrierMeasurementsV3(&measurementReport, canon)
	out.Carriers, out.AntennaStats, out.Measurements = carrierReport, rxReport, measurementReport
	out.Neighbours, out.NeighboursNote, err = readMIPCNeighbours(cfg)
	if out.Neighbours == nil {
		out.Neighbours = []neighbourRow{}
	}
	if err != nil {
		out.NeighboursError = err.Error()
	}
	return out, nil
}

// runStatusFull prints mc7510ctl-style Connected Mast + per-carrier PHY/RX
// detail from AT+EDMFAPP=6,4 / 6,9 / 6,10 via SSH ATCI.
func runStatusFull(c *Client, cfg Config, g Globals, primary map[string]any) {
	sf, err := collectStatusFull(cfg, primary)
	if err != nil {
		fail("status full: %v", err)
	}
	if g.jsonOut {
		printJSON(sf)
		return
	}
	carrierReport, rxReport, measurementReport := sf.Carriers, sf.AntennaStats, sf.Measurements
	var lteCarriers, nrCarriers []carrierDetail
	for _, carrier := range carrierReport.Carriers {
		if carrier.RAT == "NR" {
			nrCarriers = append(nrCarriers, carrier)
		} else {
			lteCarriers = append(lteCarriers, carrier)
		}
	}

	fmt.Println("Connected Mast:")
	fmt.Println(strings.Repeat("=", len("Connected Mast:")))
	printConnectedMastFromPrimary(primary, len(lteCarriers) > 0 || primaryHasRAT(primary, "4G"), len(nrCarriers) > 0 || primaryHasRAT(primary, "5G"))
	fmt.Printf("Current PHY Rate: DL %.1f Mbps / UL %.1f Mbps\n", carrierReport.DLMbps, carrierReport.ULMbps)
	if sf.CarriersSource == "primary_fallback" {
		fmt.Println("(EDMFAPP 6,4 carrier PHY unavailable this sample; identity from primary radio)")
	}
	fmt.Println()
	printCarrierSection("5G Carriers", nrCarriers, rxReport.Paths, measurementReport.Carriers)
	printCarrierSection("4G Carriers", lteCarriers, rxReport.Paths, measurementReport.Carriers)
	if len(lteCarriers) == 0 && len(nrCarriers) == 0 {
		fmt.Println("No carrier detail available from EDMFAPP or primary radio.")
		fmt.Println()
	}
	fmt.Println("Neighbour Cells")
	fmt.Println(strings.Repeat("-", len("Neighbour Cells")))
	if sf.NeighboursError != "" {
		fmt.Printf("Neighbour probe unavailable: %s\n", sf.NeighboursError)
		return
	}
	showMIPCNeighbours(sf.Neighbours)
	if sf.NeighboursNote != "" {
		fmt.Println(sf.NeighboursNote + ".")
	}
}

func primaryHasRAT(primary map[string]any, key string) bool {
	var item map[string]any
	switch key {
	case "4G":
		item, _ = primary["Item4G"].(map[string]any)
	case "5G":
		item, _ = primary["Item5G"].(map[string]any)
	}
	return item != nil && field(item, "Active_Band") != "-"
}

// carriersFromPrimary builds minimal LTE_PCC / NR_PCC rows from the web
// primary-radio snapshot when EDMFAPP 6,4 has no carrier records.
func carriersFromPrimary(primary map[string]any) []carrierDetail {
	var out []carrierDetail
	if item, ok := primary["Item4G"].(map[string]any); ok && field(item, "Active_Band") != "-" {
		out = append(out, carrierFromPrimaryItem("LTE", "LTE_PCC", "LTE PCC", item, "EARFCN"))
	}
	if item, ok := primary["Item5G"].(map[string]any); ok && field(item, "Active_Band") != "-" {
		out = append(out, carrierFromPrimaryItem("NR", "NR_PCC", "NR PCC", item, "NARFCN"))
	}
	return out
}

func carrierFromPrimaryItem(rat, role, rawRole string, item map[string]any, chanKey string) carrierDetail {
	band, _ := strconv.Atoi(strings.TrimLeft(strings.ToUpper(field(item, "Active_Band")), "BN"))
	pci, _ := strconv.Atoi(field(item, "PCI"))
	arfcn, _ := strconv.Atoi(field(item, chanKey))
	detail := carrierDetail{
		Role: role, RawRole: rawRole, RAT: rat,
		Band: band, PCI: pci, ARFCN: arfcn,
		DLModulation: "-", ULModulation: "-",
	}
	bw := trimMHz(strings.TrimSpace(field(item, "BandWidth")))
	if mhz, err := strconv.ParseFloat(bw, 64); err == nil && mhz > 0 {
		detail.DLBandwidthMHz = &mhz
		if rat == "LTE" {
			ul := field(item, "UL_FREQ")
			if ul != "" && ul != "-" {
				detail.ULBandwidthMHz = &mhz
			}
		}
	}
	return detail
}
