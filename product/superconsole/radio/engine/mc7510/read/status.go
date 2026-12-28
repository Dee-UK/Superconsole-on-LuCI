// Package read turns MC7510 modem answers into radio contract v2. ZTE's netinfo gives
// the carrier list, identity and signal. EDMFAPP adds what the modem reports about
// each carrier and what the latest sample shows. The two are joined by band, PCI and
// channel, because SCC numbering differs between reports. One failed diagnostic read
// never hides the rest.
package read

import (
	"encoding/json"
	"fmt"
	"strconv"
	"strings"

	"modemctl/contract"
	"modemctl/mc7510/modem"
	"modemctl/mtkphy"
)

const source = "EDMFAPP 6,4"

// Provider names this adapter in every reply.
const Provider = "zte-mc7510"

// Capabilities describes what this adapter serves. Actions are the changes enabled on
// this modem, each after its own live test.
func Capabilities(m modem.Modem, actions []string) contract.Capabilities {
	c := contract.Capabilities{Model: "ZTE MC7510", RATs: []string{"LTE", "NR"},
		Features: []string{"status", "carriers", "bands", "mode", "locks", "neighbours", "whitelist", "antenna", "diagnostics", "at"},
		Actions:  actions,
		Notices:  []string{}}
	if info, err := m.Call("zwrt_zte_mdm.api", "get_zwrt_common_info"); err == nil {
		c.Firmware = text(info, "wa_inner_version")
	}
	return c
}

// Status reads one coherent sample. It fails only if netinfo does: without that there
// is no carrier list to describe.
func Status(m modem.Modem, observedAt int64) (contract.Status, error) {
	n, err := m.Call("zte_nwinfo_api", "nwinfo_get_netinfo")
	if err != nil {
		return contract.Status{ObservedAt: observedAt, Mode: "No service", Connection: "unavailable",
			Serving: []contract.Cell{}, Carriers: []contract.Carrier{}}, err
	}
	s := fromNetinfo(n, observedAt)
	if raw, err := m.Read("AT+EDMFAPP=6,4"); err != nil {
		s.Warnings = append(s.Warnings, "PHY sample unavailable")
	} else if report, err := mtkphy.ParseCarrierReport(raw); err != nil {
		s.Warnings = append(s.Warnings, "PHY sample could not be decoded")
	} else if len(report.Carriers) > 0 {
		applyPHY(&s, report, readPaths(m, report, &s))
	}
	s.Bandwidth = sumBandwidth(s)
	return s, nil
}

func readPaths(m modem.Modem, report mtkphy.CarrierReport, s *contract.Status) map[string][]contract.ReceivePath {
	raw, err := m.Read("AT+EDMFAPP=6,9")
	if err != nil {
		s.Warnings = append(s.Warnings, "Receive paths unavailable")
		return nil
	}
	paths, err := mtkphy.CarrierPaths(raw, report)
	if err != nil {
		s.Warnings = append(s.Warnings, "Receive paths could not be decoded")
	}
	return paths
}

// fromNetinfo applies the firmware rules preserved from the driver: SA has no LTE
// anchor and may keep a stale LTE list, and wan_active_band can name an NR band.
func fromNetinfo(n map[string]any, observedAt int64) contract.Status {
	sa := isSA(n)
	lte := records(text(n, "lteca"))
	if sa {
		lte = nil
	}
	nr := nrCarriers(n)
	wanBand := lteBand(text(n, "wan_active_band"))
	hasLTE := !sa && (len(lte) > 0 || wanBand != "")
	s := contract.Status{ObservedAt: observedAt, Mode: mode(n, hasLTE, len(nr) > 0), Connection: "no_service",
		Serving: []contract.Cell{}, Carriers: []contract.Carrier{}}
	if s.Mode != "No service" {
		s.Connection = "registered"
		s.Operator = operator(n)
		s.ENB = enb(n)
	}
	lteSignal := func() (*float64, *float64, *float64) {
		return signal(text(n, "lte_rsrp"), -156, -30), signal(text(n, "lte_rsrq"), -43, 20), signal(text(n, "lte_snr"), -30, 60)
	}
	if hasLTE {
		cell := contract.Cell{RAT: "LTE", Band: "B" + wanBand, Channel: integer(text(n, "wan_active_channel")), PCI: integer(text(n, "lte_pci"))}
		if len(lte) > 0 {
			if f := fields(lte[0]); len(f) >= 5 {
				cell.Band, cell.Channel, cell.PCI = "B"+f[1], integer(f[3]), integer(f[0])
			}
		}
		cell.RSRP, cell.RSRQ, cell.SINR = lteSignal()
		s.Serving = append(s.Serving, cell)
	}
	s.Carriers = append(s.Carriers, nr...)
	if len(nr) > 0 {
		c := nr[0]
		s.Serving = append(s.Serving, contract.Cell{RAT: "NR", Band: c.Band, Channel: c.Channel, PCI: c.PCI, RSRP: c.RSRP, RSRQ: c.RSRQ, SINR: c.SINR})
	}
	signals := records(text(n, "ltecasig"))
	for i, record := range lte {
		f := fields(record)
		if len(f) < 5 {
			continue
		}
		c := contract.Carrier{Role: "LTE PCC", RAT: "LTE", Band: "B" + f[1], Channel: integer(f[3]), PCI: integer(f[0]),
			BandwidthMHz: mhz(f[4])}
		if i == 0 {
			c.RSRP, c.RSRQ, c.SINR = lteSignal()
		} else {
			c.Role = "LTE SCC " + strconv.Itoa(i)
			if i <= len(signals) {
				if v := fields(signals[i-1]); len(v) >= 3 {
					c.RSRP, c.RSRQ, c.SINR = signal(v[0], -156, -30), signal(v[1], -43, 20), signal(v[2], -30, 60)
				}
			}
		}
		s.Carriers = append(s.Carriers, c)
	}
	for i := range s.Carriers {
		s.Carriers[i].Activation = contract.ActivationFrom(false, nil, source)
		s.Carriers[i].Scheduling = contract.SchedulingFrom(false, nil, nil, false)
	}
	return s
}

func operator(n map[string]any) *contract.Operator {
	mcc, mnc := text(n, "rmcc"), text(n, "rmnc")
	if mcc == "" || mnc == "" {
		return nil
	}
	if len(mnc) == 1 {
		mnc = "0" + mnc
	}
	return &contract.Operator{PLMN: mcc + mnc, Name: firstOf(n, "network_provider_fullname", "network_provider")}
}

func nrCarriers(n map[string]any) []contract.Carrier {
	band := strings.TrimPrefix(strings.ToUpper(firstOf(n, "nr_ca_pcell_band", "nr5g_action_band", "nr5g_active_band")), "N")
	arfcn := firstOf(n, "nr_ca_pcell_freq", "nr5g_action_channel")
	if band == "" || arfcn == "" {
		return nil
	}
	out := []contract.Carrier{{Role: "NR PCC", RAT: "NR", Band: "N" + band, Channel: integer(arfcn), PCI: integer(text(n, "nr5g_pci")),
		BandwidthMHz: mhz(firstOf(n, "nr_ca_pcell_bandwidth", "nr5g_nsa_bandwidth", "nr5g_bandwidth")),
		RSRP:         signal(firstOf(n, "Z5g_rsrp", "nr5g_rsrp", "5g_rx0_rsrp"), -156, -30),
		RSRQ:         signal(firstOf(n, "Z5g_rsrq", "nr5g_rsrq"), -43, 20),
		SINR:         signal(firstOf(n, "Z5g_SINR", "nr5g_snr"), -30, 60)}}
	// Firmware revisions use several names for the same secondary-carrier list.
	for i, record := range records(firstOf(n, "nr_multi_ca_scell_info", "nrca", "nr_ca_scell_info", "nr_scell_info")) {
		f := fields(record)
		if len(f) < 10 {
			continue
		}
		out = append(out, contract.Carrier{Role: "NR SCC " + strconv.Itoa(i+1), RAT: "NR",
			Band: "N" + strings.TrimPrefix(strings.ToUpper(f[3]), "N"), Channel: integer(f[4]), PCI: integer(f[1]), BandwidthMHz: mhz(f[5]),
			RSRP: signal(f[7], -156, -30), RSRQ: signal(f[8], -43, 20), SINR: signal(f[9], -30, 60)})
	}
	return out
}

func key(rat string, band int, pci, channel *int) string {
	if pci == nil || channel == nil {
		return ""
	}
	return fmt.Sprintf("%s/%d/%d/%d", rat, band, *pci, *channel)
}

func bandNumber(band string) int {
	n, _ := strconv.Atoi(strings.TrimLeft(band, "BN"))
	return n
}

// A complete current EDMFAPP list determines membership. Use the platform's
// cell measurements only for matching RAT, band, PCI and channel.
func applyPHY(s *contract.Status, report mtkphy.CarrierReport, paths map[string][]contract.ReceivePath) {
	s.PHYSampled = true
	byKey := make(map[string]contract.Carrier, len(s.Carriers))
	for _, c := range s.Carriers {
		if k := key(c.RAT, bandNumber(c.Band), c.PCI, c.Channel); k != "" {
			byKey[k] = c
		}
	}
	s.Carriers = make([]contract.Carrier, 0, len(report.Carriers))
	for _, d := range report.Carriers {
		pci, channel := d.PCI, d.ARFCN
		c := byKey[key(d.RAT, d.Band, &pci, &channel)]
		c.Role, c.RAT, c.Band = d.RawRole, d.RAT, d.BandLabel()
		c.PCI, c.Channel = &pci, &channel
		if d.DLBandwidthMHz != nil {
			c.BandwidthMHz = d.DLBandwidthMHz
		}
		c.ApplyMeasurement(d, paths[d.Role], true, source)
		s.Carriers = append(s.Carriers, c)
	}
}

func sumBandwidth(s contract.Status) contract.Bandwidth {
	var configured, scheduled float64
	seen := false
	for _, c := range s.Carriers {
		if c.BandwidthMHz == nil {
			continue
		}
		seen = true
		configured += *c.BandwidthMHz
		if c.Scheduling.State == contract.SchedulingObserved {
			scheduled += *c.BandwidthMHz
		}
	}
	var out contract.Bandwidth
	if seen {
		out.ConfiguredMHz = &configured
	}
	if seen && s.PHYSampled {
		out.ScheduledMHz = &scheduled
	}
	return out
}

func mode(n map[string]any, hasLTE, hasNR bool) string {
	switch {
	case isSA(n):
		return "5G SA"
	case isNSA(n):
		return "5G NSA"
	case hasNR && !hasLTE:
		return "5G SA"
	case hasLTE:
		return "LTE"
	}
	return "No service"
}

func isNSA(n map[string]any) bool {
	v := strings.ToUpper(strings.TrimSpace(text(n, "network_type")))
	return v == "ENDC" || v == "LTE-NSA" || v == "LTE_NSA" || v == "NSA"
}

func isSA(n map[string]any) bool {
	v := strings.ToUpper(strings.TrimSpace(text(n, "network_type")))
	return v == "SA" || v == "NR5G-SA" || v == "NR5G_SA"
}

// lteBand takes the band from "LTE BAND 20". An NR value such as "n28" gives nothing.
func lteBand(v string) string {
	parts := strings.Fields(v)
	if len(parts) > 0 {
		if _, err := strconv.Atoi(parts[len(parts)-1]); err == nil {
			return parts[len(parts)-1]
		}
	}
	return ""
}

// enb is the serving LTE mast: a 28-bit cell ID less its 8-bit sector. On SA the cell ID
// is NR's, whose gNB length varies by network, so there is no answer to give.
func enb(n map[string]any) *int {
	id, err := strconv.Atoi(text(n, "cell_id"))
	if err != nil || isSA(n) || id <= 0 || id >= 1<<28 {
		return nil
	}
	v := id >> 8
	return &v
}

// Text reads one netinfo field as text.
func Text(m map[string]any, key string) string { return text(m, key) }

// Registered says whether netinfo describes a network connection.
func Registered(n map[string]any) bool { return fromNetinfo(n, 0).Connection == "registered" }

func text(m map[string]any, key string) string {
	switch v := m[key].(type) {
	case nil:
		return ""
	case string:
		return v
	case float64:
		return strconv.FormatFloat(v, 'f', -1, 64)
	case json.Number:
		return v.String()
	default:
		return fmt.Sprint(v)
	}
}

func firstOf(m map[string]any, keys ...string) string {
	for _, k := range keys {
		if v := text(m, k); v != "" {
			return v
		}
	}
	return ""
}

func records(v string) []string {
	out := []string{}
	for _, part := range strings.Split(v, ";") {
		if part = strings.TrimSpace(part); part != "" {
			out = append(out, part)
		}
	}
	return out
}

func fields(v string) []string {
	out := strings.Split(v, ",")
	for i := range out {
		out[i] = strings.TrimSpace(out[i])
	}
	return out
}

func integer(v string) *int {
	n, err := strconv.Atoi(strings.TrimSpace(v))
	if err != nil {
		return nil
	}
	return &n
}

func mhz(v string) *float64 {
	v = strings.TrimSpace(v)
	if len(v) >= 3 && strings.EqualFold(v[len(v)-3:], "MHz") {
		v = strings.TrimSpace(v[:len(v)-3])
	}
	f, err := strconv.ParseFloat(v, 64)
	if err != nil || f < 1 || f > 400 {
		return nil
	}
	return &f
}

// signal parses a reading. ZTE uses 0 and -32768 for no value.
func signal(v string, lo, hi float64) *float64 {
	v = strings.TrimSpace(v)
	if v == "" || v == "0" || v == "-32768" {
		return nil
	}
	f, err := strconv.ParseFloat(v, 64)
	if err != nil || f < lo || f > hi {
		return nil
	}
	return &f
}
