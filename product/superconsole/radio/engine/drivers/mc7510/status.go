//go:build operatortool

package mc7510

import (
	"encoding/csv"
	"errors"
	"flag"
	"fmt"
	"io"
	"math/big"
	"os"
	"strconv"
	"strings"
	"text/tabwriter"
	"time"

	"modemctl/core"
)

// formatATI collapses a raw ATI response (one or more \r\n-terminated
// lines, e.g. manufacturer/model/revision, plus a trailing "OK") into a
// single " / "-joined line suitable for one info-table row. Blank lines and
// a trailing bare "OK" are dropped; everything else is kept in order.
func formatATI(raw string) string {
	var lines []string
	for _, line := range strings.Split(strings.ReplaceAll(raw, "\r\n", "\n"), "\n") {
		line = strings.TrimSpace(line)
		if line == "" || line == "OK" {
			continue
		}
		lines = append(lines, line)
	}
	return strings.Join(lines, " / ")
}

// runInfo handles the top-level `info` command. It's two round trips where
// every other status-shaped read (status/mode/bands/cell) is one: the
// shared anonymous snapshot() (network/router/SIM, no login needed) for the
// fields info has always shown, then a second, authenticated batch call for
// the two version fields (see the ERMODE/EDMFAPP session -- neither is
// available from the no-auth endpoints snapshot() already uses). That
// second call bundles the router's own firmware version
// (zwrt_common_info.common_config's wa_inner_version) with the modem's ATI
// identity string into one request, the same batching readATBatch uses for
// multiple AT reads. If it fails -- most likely because no session is
// cached and no password is configured -- info still prints everything the
// anonymous snapshot already gave it instead of failing the whole command;
// the version fields are just left blank.
func runInfo(c *Client, cfg Config, g Globals) {
	snapshot, err := c.snapshot()
	if err != nil {
		fail("read status: %v", err)
	}
	var firmware, modem string
	// The firmware version isn't served by any bespoke ubus object -- the
	// web UI reads it the same way it reads any other OpenWrt-style
	// configuration, via a standard `uci get` on a config file named after
	// the object ("zwrt_common_info") and a section within it
	// ("common_config"); the fields come back nested one level down, under
	// "values" (see nested() in util.go). Traced from the web UI's own
	// service_helper.js (createUciGetRequest) after zwrt_common_info as a
	// bespoke object returned "RPC -32000: Object not found" on live
	// hardware -- there is no such object, only a uci config by that name.
	results, itemErrs, err := callBatch(c, cfg, g,
		callSpec{Object: "uci", Method: "get", Args: map[string]any{"config": "zwrt_common_info", "section": "common_config"}},
	)
	switch {
	case err != nil:
		// Systemic failure (login itself failed, or the round trip never
		// completed) -- neither call ran, so both fields stay blank.
		fmt.Fprintln(os.Stderr, "note: firmware/modem version needs login:", err)
	default:
		// The two calls succeed or fail independently: either one being
		// unavailable shouldn't cost the other its result.
		if itemErrs[0] != nil {
			fmt.Fprintln(os.Stderr, "note: firmware version unavailable:", itemErrs[0])
		} else {
			firmware = first(nested(results[0], "values"), "wa_inner_version")
		}

	}
	if raw, _, atErr := executeAT(c, cfg, g, "ATI", "auto", true); atErr == nil {
		modem = formatATI(raw)
	} else {
		fmt.Fprintln(os.Stderr, "note: modem version unavailable:", atErr)
	}
	if g.jsonOut {
		printJSON(map[string]any{
			"network":          snapshot.Network,
			"router":           snapshot.Router,
			"sim":              snapshot.SIM,
			"firmware_version": firmware,
			"modem_version":    modem,
		})
		return
	}
	w := tabwriter.NewWriter(os.Stdout, 0, 4, 2, ' ', 0)
	pair(w, "Model", "ZTE G5F / MC7510")
	pair(w, "UI profile", "MC8830")
	pair(w, "Management", cfg.Router)
	pair(w, "Operation mode", first(snapshot.Router, "opms_wan_mode"))
	pair(w, "SIM state", first(snapshot.SIM, "sim_states", "modem_main_state"))
	pair(w, "Network", first(snapshot.Network, "network_type"))
	pair(w, "Firmware version", firmware)
	pair(w, "Modem version", modem)
	w.Flush()
}

// printStatusQuick is the default `status` output: the existing carrier-topology
// table, a compact live PHY-activity summary (when EDMFAPP 6,4 was available),
// then the static band-lock configuration. Use `status full` for the detailed
// per-carrier TBS and receive-path breakdown.
func printStatusQuick(s radioSnapshot, carrierReport *carrierReport, endc endcRegistration) {
	n := s.Network
	printStatusHeader(n)
	printCarrierTable(n)
	fmt.Println()
	if carrierReport != nil {
		printPHYActivity(*carrierReport)
	} else {
		printPHYActivityUnavailable()
	}
	fmt.Println()
	fmt.Println("MC7510 radio configuration")
	fmt.Println("==========================")
	w := tabwriter.NewWriter(os.Stdout, 0, 2, 2, ' ', 0)
	lteBands, _ := safeLTEBandDisplay(n)
	pair(w, "Bearer", bearerName(first(n, "net_select")))
	pair(w, "LTE enabled", lteBands)
	pair(w, "LTE cell lock", blankStatus(first(n, "lock_lte_cell")))
	pair(w, "NR restricted?", endc.Restricted)
	pair(w, "EN-DC Supported?", endc.Supported)
	// endc.Available stays hidden until the AT+EGREG endc_available value is
	// understood. It reads 0 while an NR leg is already connected.
	pair(w, "NR SA enabled", safeNRBandDisplay(first(n, "nr5g_sa_band_lock")))
	pair(w, "NR NSA enabled", safeNRBandDisplay(first(n, "nr5g_nsa_band_lock")))
	pair(w, "NR cell lock", blankStatus(first(n, "lock_nr_cell")))
	w.Flush()
}

// endcRegistration is the EN-DC summary from the long AT+EGREG? response.
// Restricted is dcnr_restricted, Supported is endc_sib_status, and Available
// is endc_available. Empty strings render as "-" via pair().
type endcRegistration struct {
	Restricted string
	Supported  string
	Available  string
}

// parseEGREGENDC reads the three flags that follow RAC in
// +EGREG: <n>,<stat>,<tac>,<ci>,<eAct>,<rac>,<nw_existence>,<roam>,
// <dcnr_restricted>,<endc_sib_status>,<endc_available>,...
// A short registration report leaves the three fields blank.
func parseEGREGENDC(raw string) endcRegistration {
	var line string
	for _, part := range strings.Split(strings.ReplaceAll(raw, "\r\n", "\n"), "\n") {
		part = strings.TrimSpace(part)
		if strings.HasPrefix(part, "+EGREG:") && !strings.Contains(part, "(") {
			line = strings.TrimSpace(strings.TrimPrefix(part, "+EGREG:"))
			break
		}
	}
	if line == "" {
		return endcRegistration{}
	}
	reader := csv.NewReader(strings.NewReader(line))
	reader.TrimLeadingSpace = true
	fields, err := reader.Read()
	if err != nil || len(fields) < 11 {
		return endcRegistration{}
	}
	return endcRegistration{
		Restricted: yesNo01(fields[8]),
		Supported:  yesNo01(fields[9]),
		Available:  yesNo01(fields[10]),
	}
}

func yesNo01(v string) string {
	switch strings.TrimSpace(v) {
	case "1":
		return "Yes"
	case "0":
		return "No"
	default:
		return ""
	}
}

// Quick status is web-only so startup does not touch SSH key files.
// Each optional read is sent separately to the modem's single AT channel.
func readQuickStatusAT(c *Client, cfg Config, g Globals) (edmfapp, egreg string) {
	if raw, err := readATBatch(c, cfg, g, "AT+EDMFAPP=6,4"); err == nil {
		edmfapp = raw[0]
	}
	if raw, err := readATBatch(c, cfg, g, "AT+EGREG?"); err == nil {
		egreg = raw[0]
	}
	return
}

// printPHYActivity adds the scheduler/PHY view to quick `status`. TBS is
// deliberately omitted here; it remains available in `status full`.
func printPHYActivityUnavailable() {
	fmt.Println("PHY activity")
	fmt.Println("------------")
	fmt.Println("PHY data unavailable at this time.")
}

func printPHYActivity(report carrierReport) {
	fmt.Println("PHY activity")
	fmt.Println("------------")
	w := tabwriter.NewWriter(os.Stdout, 0, 2, 2, ' ', 0)
	fmt.Fprintln(w, "Role\tBand\tDL L\tDL Mod\tPRB\tMCS\tRate\tUL L\tUL Mod\tPRB\tMCS\tRate")
	fmt.Fprintln(w, "-------\t----\t----\t-------\t---\t---\t---------\t----\t-------\t---\t---\t---------")
	for _, carrier := range report.Carriers {
		fmt.Fprintf(w, "%s\t%s%d\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n",
			quickCarrierRole(carrier.Role), ratPrefix(carrier.RAT), carrier.Band,
			carrierValue(carrier.DLLayers), carrier.DLModulation, carrierValue(carrier.DLPRB), carrierValue(carrier.DLMCS), carrierRate(carrier.DLMbps),
			carrierValue(carrier.ULLayers), carrier.ULModulation, carrierValue(carrier.ULPRB), carrierValue(carrier.ULMCS), carrierRate(carrier.ULMbps))
	}
	fmt.Fprintf(w, "Total\t\t\t\t\t\t%.1f Mbps\t\t\t\t\t%.1f Mbps\n", report.DLMbps, report.ULMbps)
	w.Flush()
}

func quickCarrierRole(role string) string {
	if strings.HasPrefix(role, "LTE_SCC") {
		return strings.TrimPrefix(role, "LTE_")
	}
	return role
}

func carrierRate(v *float64) string {
	if v == nil {
		return "-"
	}
	return fmt.Sprintf("%.1f Mbps", *v)
}

func carrierPower(v *int) string {
	if v == nil {
		return "-"
	}
	return fmt.Sprintf("%d dBm", *v)
}

// runStatusFull is `status full`: a "Connected Mast" identity line (mode,
// tower, TAC, PLMN/provider), then one block per active carrier -- grouped
// 5G first, then 4G -- each showing its topology, aggregation detail, and
// every antenna receive path's live signal. A RAT section that has no
// active carriers (no NR in LTE-only, no LTE in SA) is left out entirely
// rather than printed empty.
func runStatusFull(c *Client, cfg Config, g Globals, s radioSnapshot) {
	// EDMFAPP 6,4 (carriers), 6,9 (antenna paths), and 6,10 (path
	// loss/rank/signal/TRS carrier measurements) are independent reads, so they
	// go in one ubus batch instead of three sequential round trips -- see
	// readATBatch.
	atResults, err := readATBatch(c, cfg, g, "AT+EDMFAPP=6,4", "AT+EDMFAPP=6,9", "AT+EDMFAPP=6,10")
	if err != nil {
		fail("read carrier/antenna details: %v", err)
	}
	carrierReport, err := parseCarrierReport(atResults[0])
	if err != nil {
		fail("decode carrier details: %v", err)
	}
	rxReport, err := parseRXPathReport(atResults[1])
	if err != nil {
		fail("decode antenna statistics: %v", err)
	}
	measurementReport, err := parseCarrierMeasurementReport(atResults[2])
	if err != nil {
		fail("decode carrier measurements: %v", err)
	}
	canon := canonicalRoleMap(carrierReport)
	relabelRXPaths(&rxReport, canon)
	relabelCarrierMeasurements(&measurementReport, canon)
	n := s.Network
	neighbours := parseNeighbours(n)
	if g.jsonOut {
		printJSON(map[string]any{"network": s, "carriers": carrierReport, "antenna_stats": rxReport, "measurements": measurementReport, "neighbours": neighbours})
		return
	}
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
	printConnectedMastLine(n, len(lteCarriers) > 0, len(nrCarriers) > 0)
	fmt.Printf("Current PHY Rate: DL %.1f Mbps / UL %.1f Mbps\n", carrierReport.DLMbps, carrierReport.ULMbps)
	fmt.Println()
	printCarrierSection("5G Carriers", nrCarriers, rxReport.Paths, measurementReport.Carriers)
	printCarrierSection("4G Carriers", lteCarriers, rxReport.Paths, measurementReport.Carriers)
	// Folded in from the former standalone `diagnostics neighbours` command --
	// the modem's public neighbour report (PCI/EARFCN only, no per-neighbour
	// signal) is thin enough on its own that it never earned a top-level
	// command; it belongs here instead, alongside the rest of the detailed
	// picture. If AT+EDMFAPP=6,5 is ever cracked into real per-neighbour
	// signal data, that's the point to reconsider giving it its own command.
	fmt.Println("Neighbour Cells")
	fmt.Println(strings.Repeat("-", len("Neighbour Cells")))
	showNeighbours(n)
}

// connectionModeLabel uses the firmware's explicit SA/NSA state when present,
// then falls back to carrier presence. wan_active_band can contain an NR band.
func connectionModeLabel(n map[string]any, hasLTE, hasNR bool) string {
	switch {
	case isSAStatus(n):
		return "SA"
	case isNSAStatus(n):
		return "NSA"
	case hasNR && !hasLTE:
		return "SA"
	case hasLTE:
		return "LTE"
	default:
		return "-"
	}
}

// printConnectedMastLine is the one-line identity summary at the top of
// `status full`: connection mode plus the same Tower/TAC/PLMN(+provider)
// line quick `status` shows.
func printConnectedMastLine(n map[string]any, hasLTE, hasNR bool) {
	fmt.Println("Connection Mode " + connectionModeLabel(n, hasLTE, hasNR) + "  " + towerTACPLMNLine(n))
}

// printCarrierSection renders one RAT's carrier group ("5G Carriers" or "4G
// Carriers") for `status full`. Nothing is printed when the RAT has no
// active carriers, so an LTE-only connection omits "5G Carriers" and a
// standalone-5G connection omits "4G Carriers".
func printCarrierSection(title string, carriers []carrierDetail, paths []rxPathDetail, measurements []carrierMeasurementDetail) {
	if len(carriers) == 0 {
		return
	}
	fmt.Println(title)
	fmt.Println(strings.Repeat("-", len(title)))
	for _, carrier := range carriers {
		printCarrierDetailBlock(carrier, pathsForRole(paths, carrier.Role), measurementForRole(measurements, carrier.Role))
	}
}

// printCarrierDetailBlock renders one carrier (PCC or SCC) using the
// authoritative EDMFAPP 6,10 Rank and carrier measurements. The 6,4
// layer/state-like values remain useful as scheduler/PHY indicators, but are
// deliberately labelled "Sched" rather than "Layers".
func printCarrierDetailBlock(carrier carrierDetail, paths []rxPathDetail, measurement *carrierMeasurementDetail) {
	fmt.Printf("++%s++\n", carrierLabel(carrier.Role))
	channelLabel := "EARFCN"
	if carrier.RAT == "NR" {
		channelLabel = "SSB ARFCN"
	}
	fmt.Printf("%s%d  %s  %s %d  PCI %d", ratPrefix(carrier.RAT), carrier.Band,
		carrierBandwidth(carrier.DLBandwidthMHz, carrier.DLBandwidthCode), channelLabel, carrier.ARFCN, carrier.PCI)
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
	freqHeader := "Frequency"
	if carrier.RAT == "NR" {
		// NR modem ARFCN is SSB, not the carrier centre (unlike LTE EARFCN).
		freqHeader = "SSB"
	}
	w := tabwriter.NewWriter(os.Stdout, 0, 2, 2, ' ', 0)
	fmt.Fprintf(w, "Dir\t%s\tSched\tMod\tPRB\tMCS\tPower\tPUSCH\tTBS\tRate\n", freqHeader)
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

// ratPrefix gives the conventional band-number prefix for a RAT string: "N"
// for NR, "B" for anything else (LTE).
func ratPrefix(rat string) string {
	if rat == "NR" {
		return "N"
	}
	return "B"
}

// modeSelectValues maps the CLI's `mode set` names to the router's
// net_select values.
var modeSelectValues = map[string]string{"auto": "WL_AND_5G", "5g-lte": "4G_AND_5G", "sa": "Only_5G", "lte-3g": "WCDMA_AND_LTE", "lte": "Only_LTE"}

// runModeSet handles `mode set auto|5g-lte|sa|lte-3g|lte`.
func runModeSet(c *Client, cfg Config, g Globals, args []string) {
	if len(args) != 3 {
		fail("mode set requires auto|5g-lte|sa|lte-3g|lte")
	}
	mode, ok := modeSelectValues[strings.ToLower(args[2])]
	if !ok {
		fail("unknown mode %q", args[2])
	}
	confirmAndRun(c, cfg, g, callSpec{"zte_nwinfo_api", "nwinfo_set_netselect", map[string]any{"net_select": mode}}, "Set radio mode to "+args[2], true)
}

// carrierLabel turns a canonical role (LTE_PCC, NR_SCC1, ...) into the
// mockup's "PCC"/"SCC1" heading text.
func carrierLabel(role string) string {
	if idx := strings.Index(role, "_SCC"); idx >= 0 {
		return "SCC" + role[idx+len("_SCC"):]
	}
	return "PCC"
}

// nrTDDBands lists the NR bands this modem/market combination uses that are
// time-division duplex, where uplink and downlink share one frequency. For
// any other NR band (FDD, or one not yet seen in the field), computing a
// distinct UL frequency needs a band-specific duplex-offset table this
// codebase doesn't have, so UL Frequency is left unavailable rather than
// guessed -- the same "don't invent a value" rule as elsewhere.
var nrTDDBands = map[int]bool{41: true, 48: true, 77: true, 78: true, 79: true, 90: true, 96: true, 259: true}

// carrierFrequencies gives a carrier's DL and UL frequency in MHz.
// LTE EARFCN maps to the channel centre via the duplex table (empty UL for
// SDL band 32). For NR the modem's reported ARFCN is the SSB frequency, not
// the carrier centre — callers should label it as SSB. On known TDD bands UL
// equals that same SSB-derived value; otherwise UL is left blank.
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

// pathsForRole filters the (already relabelled) antenna receive-path list
// down to the paths reporting for one canonical carrier role, preserving
// the modem's own ordering (so multi-path/diversity carriers list their
// paths in the order reported).
func pathsForRole(paths []rxPathDetail, role string) []rxPathDetail {
	var out []rxPathDetail
	for _, p := range paths {
		if p.Role == role {
			out = append(out, p)
		}
	}
	return out
}

// printCarrierPathsV3 keeps the RX-path measurements neutral. For NR the
// modem exposes two RSRP-family values per path, but their exact SS-vs-CSI
// assignment is not yet source-confirmed, so they are labelled RSRP-A/B.
func printCarrierPathsV3(paths []rxPathDetail, isNR bool) {
	w := tabwriter.NewWriter(os.Stdout, 0, 4, 2, ' ', 0)
	if isNR {
		fmt.Fprintln(w, "Path\tTAS RSRP dBm\tTRS RSRP dBm\tRSSI dBm\tRSRQ dB\tTRS SNR dB")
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
	return strconv.Itoa(*v)
}

func displayFloatMetric(v *float64, suffix string) string {
	if v == nil {
		return "-"
	}
	// Preserve half-dB values without printing unnecessary trailing .0.
	return fmt.Sprintf("%g%s", *v, suffix)
}

// printCarrierTable is the carrier-topology table shared by `status` (quick)
// -- unauthenticated, using data already in the network snapshot.
// NR ARFCN→MHz is the SSB frequency; LTE EARFCN→MHz is the channel centre.
// The numbers are printed without those labels.
func printCarrierTable(n map[string]any) {
	lteCarriers := splitRecords(first(n, "lteca"))
	nrCarriers := nrStatusCarrierRows(n)
	if len(lteCarriers) == 0 && len(nrCarriers) == 0 {
		fmt.Println("Not active")
		return
	}
	signals := splitRecords(first(n, "ltecasig"))
	w := tabwriter.NewWriter(os.Stdout, 0, 2, 2, ' ', 0)
	fmt.Fprintln(w, "Role\tBand\tBW\tChannel\tFreq\tPCI\tRSRP\tRSSI\tRSRQ\tCINR\tActive")
	fmt.Fprintln(w, "-------\t----\t-----\t-------\t----\t---\t--------\t--------\t-------\t-------\t------")
	for _, r := range nrCarriers {
		fmt.Fprintf(w, "%s\t%s\t%sMHz\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n",
			r.Role, r.Band, blankStatus(r.BW), r.ARFCN, blankStatus(r.Frequency), r.PCI, r.RSRP, r.RSSI, r.RSRQ, r.SINR, r.Active)
	}
	for i, record := range lteCarriers {
		f := splitCSV(record)
		if len(f) < 5 {
			continue
		}
		role, active := "LTE_PCC", "yes"
		if i > 0 {
			role = "SCC" + strconv.Itoa(i)
			active = yesNo(f[2] == "2")
		}
		rsrp, rsrq, sinr, rssi := "-", "-", "-", "-"
		if i == 0 {
			rsrp, rsrq, sinr, rssi = statusMetric(first(n, "lte_rsrp"), "dBm"), statusMetric(first(n, "lte_rsrq"), "dB"), statusMetric(first(n, "lte_snr"), "dB"), statusMetric(first(n, "lte_rssi"), "dBm")
		} else if s := caSCCSignal(signals, i); len(s) >= 4 {
			rsrp, rsrq, sinr, rssi = statusMetric(s[0], "dBm"), statusMetric(s[1], "dB"), statusMetric(s[2], "dB"), statusMetric(s[3], "dBm")
		}
		dl, _ := lteFrequencies(f[1], f[3])
		fmt.Fprintf(w, "%s\tB%s\t%sMHz\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n",
			role, f[1], f[4], f[3], blankStatus(dl), f[0], rsrp, rssi, rsrq, sinr, active)
	}
	w.Flush()
}

type nrStatusCarrier struct {
	Role, Band, BW, ARFCN, PCI, RSRP, RSRQ, SINR, RSSI, Frequency, Active string
}

func statusBandwidth(v string) string {
	v = strings.TrimSpace(v)
	if len(v) >= 3 && strings.EqualFold(v[len(v)-3:], "MHz") {
		v = strings.TrimSpace(v[:len(v)-3])
	}
	return v
}

func isNSAStatus(n map[string]any) bool {
	v := strings.ToUpper(strings.TrimSpace(first(n, "network_type")))
	return v == "ENDC" || v == "LTE-NSA" || v == "LTE_NSA" || v == "NSA"
}

func isSAStatus(n map[string]any) bool {
	v := strings.ToUpper(strings.TrimSpace(first(n, "network_type")))
	return v == "SA" || v == "NR5G-SA" || v == "NR5G_SA"
}

func nrStatusCarrierRows(n map[string]any) []nrStatusCarrier {
	band := strings.TrimPrefix(strings.ToUpper(first(n, "nr_ca_pcell_band", "nr5g_action_band", "nr5g_action_nsa_band")), "N")
	arfcn := first(n, "nr_ca_pcell_freq", "nr5g_action_channel")
	if band == "" || arfcn == "" {
		return nil
	}
	rows := []nrStatusCarrier{{
		Role: "NR_PCC", Band: "N" + band,
		BW:        statusBandwidth(first(n, "nr_ca_pcell_bandwidth", "nr5g_nsa_bandwidth", "nr5g_bandwidth")),
		ARFCN:     arfcn,
		PCI:       blankStatus(first(n, "nr5g_pci")),
		RSRP:      statusMetric(first(n, "Z5g_rsrp", "nr5g_rsrp", "5g_rx0_rsrp"), "dBm"),
		RSRQ:      statusMetric(first(n, "Z5g_rsrq", "nr5g_rsrq"), "dB"),
		SINR:      statusMetric(first(n, "Z5g_SINR", "nr5g_snr"), "dB"),
		RSSI:      statusMetric(first(n, "Z5g_rssi", "nr5g_rssi"), "dBm"),
		Frequency: nrFrequency(arfcn),
		Active:    "yes",
	}}
	// Firmware/UI revisions have used several names for the same NR NSA
	// secondary-carrier list.  Keep the canonical field first, but accept the
	// aliases seen in modem/status responses so the table does not collapse to
	// NR_PCC when the modem supplies additional NSA legs.
	for i, raw := range splitRecords(first(n, "nr_multi_ca_scell_info", "nrca", "nr_ca_scell_info", "nr5g_ca_scell_info", "nr_scell_info", "nr5g_scell_info")) {
		f := splitCSV(raw)
		if len(f) < 10 {
			continue
		}
		cellBand := strings.TrimPrefix(strings.ToUpper(f[3]), "N")
		rssi := "-"
		if len(f) > 10 {
			rssi = statusMetric(f[10], "dBm")
		}
		rows = append(rows, nrStatusCarrier{
			Role: "NR_SCC" + strconv.Itoa(i+1), Band: "N" + cellBand,
			BW: statusBandwidth(f[5]), ARFCN: f[4], PCI: blankStatus(f[1]),
			RSRP: statusMetric(f[7], "dBm"), RSRQ: statusMetric(f[8], "dB"), SINR: statusMetric(f[9], "dB"), RSSI: rssi,
			Frequency: nrFrequency(f[4]), Active: "yes",
		})
	}
	return rows
}

func blankStatus(v string) string {
	if strings.TrimSpace(v) == "" {
		return "-"
	}
	return v
}

func statusMetric(v, suffix string) string {
	v = strings.TrimSpace(v)
	if v == "" || v == "0" || v == "-32768" {
		return "-"
	}
	return v + " " + suffix
}

func lteStatusBand(v string) string {
	parts := strings.Fields(v)
	if len(parts) > 0 {
		if _, err := strconv.Atoi(parts[len(parts)-1]); err == nil {
			return parts[len(parts)-1]
		}
	}
	return ""
}

func statusPLMN(n map[string]any) string {
	mnc := first(n, "rmnc")
	if len(mnc) == 1 {
		mnc = "0" + mnc
	}
	return first(n, "rmcc") + mnc
}

// towerTACPLMNLine is the site identity (eNodeB_ID on LTE/NSA, gNB ID on SA),
// TAC, and PLMN decoded to a provider name where recognized -- shared by
// quick `status`'s header and `status full`'s "Connected Mast" line. NSA
// keeps the LTE eNodeB: the NR leg reports unavailableNRCellID and has no
// cell identity of its own. SA has no LTE cell_id, so the header has to
// come from nr5g_cell_id.
func towerTACPLMNLine(n map[string]any) string {
	plmn := statusPLMN(n)
	line := fmt.Sprintf("Tower %s  TAC %s  PLMN %s", blankStatus(towerID(n)), blankStatus(first(n, "lac_code")), blankStatus(plmn))
	if provider := core.PLMNProvider(plmn); provider != "" {
		line += " (" + provider + ")"
	}
	return line
}

func towerID(n map[string]any) string {
	_, enb, _ := lteIdentityDecimal(first(n, "cell_id"))
	gnb := nrGnbFromCellID(first(n, "nr5g_cell_id"))
	if isSAStatus(n) && gnb != "" {
		return gnb
	}
	if enb != "" {
		return enb
	}
	return gnb
}

// printStatusHeader is the first line of quick `status`.
func printStatusHeader(n map[string]any) {
	fmt.Println(towerTACPLMNLine(n))
	fmt.Println()
}

func lteIdentityDecimal(raw string) (cell, enb, local string) {
	n, ok := parseCellIdentity(raw)
	if !ok || n == 0 {
		return "", "", ""
	}
	return fmt.Sprintf("%d (0x%07X)", n, n), strconv.FormatUint(n>>8, 10), fmt.Sprintf("%03d", n&0xff)
}

// nrGnbIDCellBits is the 3GPP default split of the 36-bit NR Cell Identity:
// 22-bit gNB ID + 14-bit cell-within-gNB. The MC7510 web UI uses the same
// split (network_information.js function C) on SA/NR5G-SA.
const nrGnbIDCellBits = 14

func nrGnbFromCellID(raw string) string {
	n, ok := parseCellIdentity(raw)
	if !ok || n == 0 || n == unavailableNRCellID {
		return ""
	}
	if gnb := n >> nrGnbIDCellBits; gnb != 0 {
		return strconv.FormatUint(gnb, 10)
	}
	// Firmware sometimes already stores the gNB ID, not the full NCI.
	return strconv.FormatUint(n, 10)
}

func parseCellIdentity(raw string) (uint64, bool) {
	s := strings.TrimSpace(raw)
	if s == "" || s == "0" {
		return 0, false
	}
	base := 10
	if strings.HasPrefix(s, "0x") || strings.HasPrefix(s, "0X") {
		s = s[2:]
		base = 16
	} else {
		for _, c := range s {
			if c >= 'A' && c <= 'F' || c >= 'a' && c <= 'f' {
				base = 16
				break
			}
		}
	}
	n, err := strconv.ParseUint(s, base, 64)
	if err != nil {
		return 0, false
	}
	return n, true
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
		"7": {2620, 2750, 2500, false}, "8": {925, 3450, 880, false}, "20": {791, 6150, 832, false},
		"28": {758, 9210, 703, false}, "32": {1452, 9920, 0, true}, "38": {2570, 37750, 2570, false},
		"40": {2300, 38650, 2300, false}, "41": {2496, 39650, 2496, false}, "42": {3400, 41590, 3400, false},
		"43": {3600, 43590, 3600, false},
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

func lteBandForEARFCN(raw string) string {
	n, err := strconv.Atoi(strings.TrimSpace(raw))
	if err != nil {
		return ""
	}
	for _, r := range []struct {
		lo, hi int
		band   string
	}{
		{0, 599, "1"}, {600, 1199, "2"}, {1200, 1949, "3"},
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

func bearerName(v string) string {
	names := map[string]string{"WL_AND_5G": "Automatic (5G/LTE/3G)", "4G_AND_5G": "5G/LTE", "Only_5G": "5G SA", "WCDMA_AND_LTE": "LTE/3G", "Only_LTE": "LTE only"}
	if name := names[v]; name != "" {
		return name + " (" + v + ")"
	}
	return blankStatus(v)
}

// unavailableNRCellID is the 28-bit all-ones value the modem reports as the
// NR Cell Identity when there isn't a real one to give -- notably the NR leg
// of an NSA/ENDC connection, which anchors on the LTE cell and has no NR SA
// cell identity of its own. Treat it as unavailable rather than a real ID.
const unavailableNRCellID = 0xFFFFFFF // 268435455

func formatCellID(v string) string {
	n, ok := parseCellIdentity(v)
	if !ok {
		if strings.TrimSpace(v) == "" || v == "0" {
			return "-"
		}
		return v
	}
	if n == unavailableNRCellID {
		return "-"
	}
	return fmt.Sprintf("%d (0x%X)", n, n)
}

func caSummary(carriers, signals string) string {
	if carriers == "" {
		return "-"
	}
	carrierParts := splitRecords(carriers)
	signalParts := splitRecords(signals)
	rows := make([]string, 0, len(carrierParts))
	for i, record := range carrierParts {
		fields := splitCSV(record)
		if len(fields) < 5 {
			rows = append(rows, record)
			continue
		}
		row := fmt.Sprintf("B%s %sMHz @%s PCI %s", fields[1], fields[4], fields[3], fields[0])
		if s := caSCCSignal(signalParts, i); len(s) >= 3 {
			row += fmt.Sprintf(" (%s/%s/%s)", s[0], s[1], s[2])
		}
		rows = append(rows, row)
	}
	return strings.Join(rows, " + ")
}

// ltecasig contains SCC records only: its first record belongs to carrier 1
// (SCC1), while carrier 0 (the PCC) uses the top-level lte_* signal fields.
func caSCCSignal(signals []string, carrierIndex int) []string {
	if carrierIndex <= 0 || carrierIndex > len(signals) {
		return nil
	}
	return splitCSV(signals[carrierIndex-1])
}

func splitRecords(v string) []string {
	parts := strings.Split(v, ";")
	out := parts[:0]
	for _, part := range parts {
		if strings.TrimSpace(part) != "" {
			out = append(out, strings.TrimSpace(part))
		}
	}
	return out
}

func splitCSV(v string) []string {
	parts := strings.Split(v, ",")
	for i := range parts {
		parts[i] = strings.TrimSpace(parts[i])
	}
	return parts
}

func printBands(network map[string]any) {
	w := tabwriter.NewWriter(os.Stdout, 0, 4, 2, ' ', 0)
	lteBands, lteMask := safeLTEBandDisplay(network)
	pair(w, "LTE enabled", lteBands)
	pair(w, "LTE mask", lteMask)
	pair(w, "NR NSA enabled", safeNRBandDisplay(first(network, "nr5g_nsa_band_lock")))
	pair(w, "NR SA enabled", safeNRBandDisplay(first(network, "nr5g_sa_band_lock")))
	pair(w, "Active LTE", first(network, "wan_active_band"))
	pair(w, "Active NR", first(network, "nr5g_action_band"))
	w.Flush()
}

// printBandsShow prefers EPBSE/EPBSEH for the enabled lists — the same source
// bands allow|block uses for preflight — so the lists the user sees cannot
// disagree with the lists a subsequent allow/block will diff against. NR
// writes then go through nwinfo_set_nrbandlock and are verified back against
// EPBSEH. Active PCC/NR still come from the router snapshot. If the router
// LTE list disagrees with EPBSE, a stderr note is printed (allow/block
// trusts EPBSE for LTE).
func printBandsShow(c *Client, cfg Config, g Globals, network map[string]any) {
	raws, err := readATBatch(c, cfg, g, "AT+EPBSE?", "AT+EPBSEH?")
	if err != nil || len(raws) < 2 {
		fmt.Fprintln(os.Stderr, "warning: EPBSE/EPBSEH read failed; bands show falling back to router snapshot (may disagree with allow/block)")
		printBands(network)
		return
	}
	lte, errLTE := parseEPBSE(raws[0])
	nr, errNR := parseEPBSEH(raws[1])
	if errLTE != nil || errNR != nil {
		fmt.Fprintf(os.Stderr, "warning: decode EPBSE/EPBSEH failed (%v / %v); falling back to router snapshot\n", errLTE, errNR)
		printBands(network)
		return
	}

	lteList := joinIntBands(lte.LTEBands)
	lteMask := formatLTEMaskHex(lte.LTEBands)
	w := tabwriter.NewWriter(os.Stdout, 0, 4, 2, ' ', 0)
	pair(w, "LTE enabled", lteList)
	pair(w, "LTE mask", lteMask)
	pair(w, "NR NSA enabled", joinIntBands(nr.NRNSABands))
	pair(w, "NR SA enabled", joinIntBands(nr.NRSABands))
	pair(w, "Active LTE", first(network, "wan_active_band"))
	pair(w, "Active NR", first(network, "nr5g_action_band"))
	w.Flush()

	routerLTE, _ := safeLTEBandDisplay(network)
	if routerLTE != "" && !strings.HasPrefix(routerLTE, "UNAVAILABLE") &&
		normalizedBandList(routerLTE) != normalizedBandList(lteList) {
		fmt.Fprintf(os.Stderr, "note: router LTE snapshot (%s) differs from EPBSE (%s); allow/block uses EPBSE\n",
			routerLTE, lteList)
	}
}

func joinIntBands(bands []int) string {
	if len(bands) == 0 {
		return "-"
	}
	parts := make([]string, len(bands))
	for i, band := range bands {
		parts[i] = strconv.Itoa(band)
	}
	return strings.Join(parts, ",")
}

func formatLTEMaskHex(bands []int) string {
	mask := new(big.Int)
	for _, band := range bands {
		mask.SetBit(mask, band-1, 1)
	}
	return "0x" + mask.Text(16)
}

func tuneCarrierBands(network map[string]any) (string, string) {
	lte := make([]string, 0)
	for _, record := range splitRecords(first(network, "lteca")) {
		fields := splitCSV(record)
		if len(fields) > 1 && fields[1] != "" {
			lte = append(lte, "B"+strings.TrimPrefix(strings.ToUpper(fields[1]), "B"))
		}
	}
	if len(lte) == 0 {
		if band := lteStatusBand(first(network, "wan_active_band")); band != "" {
			lte = append(lte, "B"+band)
		}
	}
	nr := make([]string, 0)
	if band := strings.TrimPrefix(strings.ToUpper(first(network, "nr5g_action_band")), "N"); band != "" {
		nr = append(nr, "N"+band)
	}
	for _, record := range splitRecords(first(network, "nrca", "nr_multi_ca_scell_info")) {
		fields := splitCSV(record)
		if len(fields) > 3 && fields[3] != "" {
			nr = append(nr, "N"+strings.TrimPrefix(strings.ToUpper(fields[3]), "N"))
		}
	}
	return joinOrDash(lte, "+"), joinOrDash(nr, "+")
}

func tunePCC(network map[string]any) string {
	band := lteStatusBand(first(network, "wan_active_band"))
	if band == "" {
		return "-"
	}
	identity := "B" + band
	if arfcn := first(network, "wan_active_channel"); arfcn != "" {
		identity += "@" + arfcn
	}
	if pci := first(network, "lte_pci"); pci != "" {
		identity += "/" + pci
	}
	return identity
}

func joinOrDash(values []string, separator string) string {
	if len(values) == 0 {
		return "-"
	}
	return strings.Join(values, separator)
}

func runTune(c *Client, args []string, jsonOut bool) error {
	fs := flag.NewFlagSet("tune", flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	duration := fs.Int("duration", 0, "seconds; zero runs until interrupted")
	interval := fs.Int("interval", 1, "seconds")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if fs.NArg() != 0 {
		return fmt.Errorf("unexpected tune argument %q", fs.Arg(0))
	}
	if *duration < 0 || *interval < 1 {
		return errors.New("duration must be zero or positive and interval must be positive")
	}
	var deadline time.Time
	if *duration > 0 {
		deadline = time.Now().Add(time.Duration(*duration) * time.Second)
	}
	for {
		network, err := c.networkInfo()
		if err != nil {
			return err
		}
		now := time.Now()
		lteCA, nrCA := tuneCarrierBands(network)
		ltePCC := tunePCC(network)
		if jsonOut {
			printJSON(map[string]any{
				"sample_time": now.Format(time.RFC3339), "network_type": first(network, "network_type"),
				"lte_pcc": ltePCC, "lte_pcc_band": lteStatusBand(first(network, "wan_active_band")), "lte_pcc_earfcn": first(network, "wan_active_channel"), "lte_pcc_pci": first(network, "lte_pci"),
				"lte_bands": lteCA, "lte_rsrp": first(network, "lte_rsrp"), "lte_rsrq": first(network, "lte_rsrq"), "lte_sinr": first(network, "lte_snr"),
				"nr_bands": nrCA, "nr_rsrp": first(network, "nr5g_rsrp"), "nr_rsrq": first(network, "nr5g_rsrq"), "nr_sinr": first(network, "nr5g_snr"),
			})
		} else {
			fmt.Printf("%s  LTE PCC %-16s CA %-10s RSRP %-9s RSRQ %-8s SINR %-8s | NR %-10s RSRP %-9s RSRQ %-8s SINR %-8s\n",
				now.Format("15:04:05"), ltePCC, lteCA, unit(first(network, "lte_rsrp"), " dBm"), unit(first(network, "lte_rsrq"), " dB"), unit(first(network, "lte_snr"), " dB"),
				nrCA, unit(first(network, "nr5g_rsrp"), " dBm"), unit(first(network, "nr5g_rsrq"), " dB"), unit(first(network, "nr5g_snr"), " dB"))
		}
		if !deadline.IsZero() && !now.Add(time.Duration(*interval)*time.Second).Before(deadline) {
			return nil
		}
		time.Sleep(time.Duration(*interval) * time.Second)
	}
}
