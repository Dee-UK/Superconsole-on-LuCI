package mtkphy

import (
	"encoding/csv"
	"errors"
	"fmt"
	"regexp"
	"strconv"
	"strings"

	"modemctl/measurement"
)

type CarrierReport = measurement.CarrierReport
type CarrierDetail = measurement.CarrierDetail

var carrierRole = regexp.MustCompile(`^(LTE|NR) (PCC|SCC [0-9]+)$`)

func parseCarrierInt(fields []string, index int, name string) (int, error) {
	if index >= len(fields) {
		return 0, fmt.Errorf("missing %s", name)
	}
	v, err := strconv.Atoi(strings.TrimSpace(fields[index]))
	if err != nil {
		return 0, fmt.Errorf("invalid %s %q: %w", name, fields[index], err)
	}
	return v, nil
}

func availableInt(v int) *int {
	if v == 255 || v == -255 {
		return nil
	}
	return &v
}

func tbsMbps(v *int) *float64 {
	if v == nil || *v <= 0 {
		return nil
	}
	// EDMFAPP 6,4 field behaviour matches a per-1 ms scheduled byte /
	// transport-block-like quantity. Convert bytes/ms to Mbit/s.
	mbps := float64(*v) * 8.0 / 1000.0
	// Avoid presenting a rounded "0.0 Mbps" as meaningful activity.
	if mbps < 0.05 {
		return nil
	}
	return &mbps
}

// CarrierBandwidthMHz decodes the shared MediaTek carrier bandwidth field.
func CarrierBandwidthMHz(rat string, code int) *float64 {
	var mhz float64
	if rat == "LTE" {
		values := map[int]float64{0: 1.4, 1: 3, 2: 5, 3: 10, 4: 15, 5: 20}
		var ok bool
		mhz, ok = values[code]
		if !ok {
			return nil
		}
	} else {
		// Code 11 is proven by the MC7510's simultaneous public 100 MHz report.
		if code != 11 {
			return nil
		}
		mhz = 100
	}
	return &mhz
}

func modulationName(code int) string {
	values := map[int]string{0: "BPSK", 1: "QPSK", 2: "16QAM", 3: "64QAM", 4: "256QAM", 5: "1024QAM", 6: "unknown"}
	if name, ok := values[code]; ok {
		return name
	}
	if code == 255 || code == -255 {
		return "-"
	}
	return fmt.Sprintf("code-%d", code)
}

func ParseCarrierReport(raw string) (CarrierReport, error) { return parseCarrierReport(raw, false) }

// Some T750 readers supply only the leading fields. Missing optional words
// have the same meaning as an unavailable word in a full carrier row.
func parseCarrierReport(raw string, legacy bool) (CarrierReport, error) {
	var report CarrierReport
	lteSCC, nrSCC := 0, 0
	header := false
	counts := map[string]int{}
	roles := map[string]bool{}
	for _, line := range strings.Split(strings.ReplaceAll(raw, "\r", ""), "\n") {
		line = strings.TrimSpace(line)
		if !strings.HasPrefix(line, "+EDMFAPP:") {
			continue
		}
		reader := csv.NewReader(strings.NewReader(strings.TrimSpace(strings.TrimPrefix(line, "+EDMFAPP:"))))
		reader.TrimLeadingSpace = true
		reader.FieldsPerRecord = -1
		fields, err := reader.Read()
		if err != nil {
			return report, fmt.Errorf("decode EDMFAPP record: %w", err)
		}
		if len(fields) < 3 || strings.TrimSpace(fields[0]) != "6" || strings.TrimSpace(fields[1]) != "4" {
			continue
		}
		if !strings.Contains(fields[2], "PCC") && !strings.Contains(fields[2], "SCC") {
			if header || len(fields) < 5 {
				return report, errors.New("incomplete EDMFAPP carrier header")
			}
			header = true
			report.ConnectionActivity, err = parseCarrierInt(fields, 2, "connection activity")
			if err != nil {
				return report, err
			}
			report.LTECarrierCount, err = parseCarrierInt(fields, 3, "LTE carrier count")
			if err != nil {
				return report, err
			}
			report.NRCarrierCount, err = parseCarrierInt(fields, 4, "NR carrier count")
			if err != nil {
				return report, err
			}
			continue
		}

		detail := CarrierDetail{RawRole: strings.TrimSpace(fields[2])}
		if !carrierRole.MatchString(detail.RawRole) {
			return CarrierReport{}, fmt.Errorf("invalid carrier role %q", detail.RawRole)
		}
		if strings.HasPrefix(detail.RawRole, "NR") {
			detail.RAT = "NR"
		} else {
			detail.RAT = "LTE"
		}
		base := 3
		if strings.Contains(detail.RawRole, "SCC") {
			status, err := parseCarrierInt(fields, base, "status code")
			if err != nil {
				return report, err
			}
			detail.StatusCode = &status
			ul, err := parseCarrierInt(fields, base+1, "UL configured")
			if err != nil {
				return report, err
			}
			if ul != 255 && ul != -255 {
				configured := ul != 0
				detail.ULConfigured = &configured
			}
			base += 2
			parts := strings.Fields(detail.RawRole)
			if len(parts) > 2 {
				if index, err := strconv.Atoi(parts[len(parts)-1]); err == nil {
					detail.InternalIndex = &index
				}
			}
			if detail.RAT == "LTE" {
				lteSCC++
				detail.Role = fmt.Sprintf("LTE_SCC%d", lteSCC)
			} else {
				nrSCC++
				detail.Role = fmt.Sprintf("NR_SCC%d", nrSCC)
			}
		} else if detail.RAT == "LTE" {
			detail.Role = "LTE_PCC"
		} else {
			detail.Role = "NR_PCC"
		}

		if legacy && len(fields) >= base+5 {
			for len(fields) < base+19 {
				fields = append(fields, "255")
			}
		}
		detail.Band, err = parseCarrierInt(fields, base, "band")
		if err != nil {
			return report, err
		}
		detail.PCI, err = parseCarrierInt(fields, base+1, "PCI")
		if err != nil {
			return report, err
		}
		detail.ARFCN, err = parseCarrierInt(fields, base+2, "ARFCN")
		if err != nil {
			return report, err
		}
		detail.DLBandwidthCode, err = parseCarrierInt(fields, base+3, "DL bandwidth code")
		if err != nil {
			return report, err
		}
		detail.ULBandwidthCode, err = parseCarrierInt(fields, base+4, "UL bandwidth code")
		if err != nil {
			return report, err
		}
		dlLayers, err := parseCarrierInt(fields, base+5, "DL layers")
		if err != nil {
			return report, err
		}
		ulLayers, err := parseCarrierInt(fields, base+6, "UL layers")
		if err != nil {
			return report, err
		}
		detail.DLModulationCode, err = parseCarrierInt(fields, base+7, "DL modulation")
		if err != nil {
			return report, err
		}
		detail.ULModulationCode, err = parseCarrierInt(fields, base+8, "UL modulation")
		if err != nil {
			return report, err
		}
		dlPRB, err := parseCarrierInt(fields, base+9, "DL PRB")
		if err != nil {
			return report, err
		}
		ulPRB, err := parseCarrierInt(fields, base+10, "UL PRB")
		if err != nil {
			return report, err
		}
		dlMCS, err := parseCarrierInt(fields, base+11, "DL MCS")
		if err != nil {
			return report, err
		}
		ulMCS, err := parseCarrierInt(fields, base+12, "UL MCS")
		if err != nil {
			return report, err
		}
		powerDBm, err := parseCarrierInt(fields, base+13, "power")
		if err != nil {
			return report, err
		}
		puschPowerDBm, err := parseCarrierInt(fields, base+16, "PUSCH power")
		if err != nil {
			return report, err
		}
		dlTBS, err := parseCarrierInt(fields, base+17, "DL TBS")
		if err != nil {
			return report, err
		}
		ulTBS, err := parseCarrierInt(fields, base+18, "UL TBS")
		if err != nil {
			return report, err
		}
		detail.DLBandwidthMHz = CarrierBandwidthMHz(detail.RAT, detail.DLBandwidthCode)
		detail.ULBandwidthMHz = CarrierBandwidthMHz(detail.RAT, detail.ULBandwidthCode)
		if legacy && detail.RAT == "NR" {
			widths := [...]float64{5, 10, 15, 20, 25, 30, 40, 50, 60, 80, 90, 100}
			if i := detail.DLBandwidthCode; i >= 0 && i < len(widths) {
				detail.DLBandwidthMHz = &widths[i]
			}
			if i := detail.ULBandwidthCode; i >= 0 && i < len(widths) {
				detail.ULBandwidthMHz = &widths[i]
			}
		}
		detail.DLLayers = availableInt(dlLayers)
		detail.ULLayers = availableInt(ulLayers)
		detail.DLModulation = modulationName(detail.DLModulationCode)
		detail.ULModulation = modulationName(detail.ULModulationCode)
		detail.DLPRB = availableInt(dlPRB)
		detail.ULPRB = availableInt(ulPRB)
		detail.DLMCS = availableInt(dlMCS)
		detail.ULMCS = availableInt(ulMCS)
		detail.PowerDBm = availableInt(powerDBm)
		detail.PUSCHPowerDBm = availableInt(puschPowerDBm)
		detail.DLTBS = availableInt(dlTBS)
		detail.ULTBS = availableInt(ulTBS)
		detail.DLMbps = tbsMbps(detail.DLTBS)
		// UL contribution is determined by the TBS/scheduled-byte field itself.
		// A populated uplink byte counter is separate from the scheduler slot.
		// Zero layer/modulation/PRB fields in a partial slot are unavailable.
		if ulLayers == 0 && ((detail.ULMCS != nil && *detail.ULMCS > 0) || (detail.ULTBS != nil && *detail.ULTBS > 0)) {
			detail.ULLayers, detail.ULPRB, detail.ULModulation = nil, nil, "-"
		}
		// On the MC7510 an SCC can report UL Layers/State == 0 while still
		// carrying substantial UL traffic, so do not suppress UL throughput
		// based on the UL layer/state field.
		detail.ULMbps = tbsMbps(detail.ULTBS)
		// SDL firmware may populate uplink fields from a retained scheduler slot.
		if DownlinkOnly(detail.RAT, detail.Band) {
			detail.ULConfigured, detail.ULBandwidthMHz = nil, nil
			detail.ULLayers, detail.ULPRB, detail.ULMCS = nil, nil, nil
			detail.ULModulation, detail.ULTBS, detail.ULMbps = "-", nil, nil
			detail.PowerDBm, detail.PUSCHPowerDBm = nil, nil
		}
		if detail.DLMbps != nil {
			report.DLMbps += *detail.DLMbps
		}
		if detail.ULMbps != nil {
			report.ULMbps += *detail.ULMbps
		}
		if roles[detail.RawRole] {
			return CarrierReport{}, fmt.Errorf("duplicate carrier role %q", detail.RawRole)
		}
		roles[detail.RawRole] = true
		counts[detail.RAT]++
		report.Carriers = append(report.Carriers, detail)
	}
	if !header && (!legacy || len(report.Carriers) == 0) {
		return CarrierReport{}, errors.New("missing EDMFAPP carrier report")
	}
	if header && (counts["LTE"] != report.LTECarrierCount || counts["NR"] != report.NRCarrierCount) {
		return CarrierReport{}, errors.New("EDMFAPP carrier rows disagree with topology header")
	}
	// An empty carrier list is a valid modem state: a header-only reply such as
	// "+EDMFAPP: 6,4,255,0,0" means PHY detail is unavailable right now.
	return report, nil
}

// CanonicalRoleMap maps each carrier's raw internal role string (e.g.
// "NR SCC 8", as the modem's own EDMFAPP numbering names it) to its
// canonical sequential role name (e.g. "NR_SCC1"). The EDMFAPP 6,9 antenna
// report's raw role strings are the identical text, so this gives
// RelabelRXPaths an exact correlation rather than a guess.
func CanonicalRoleMap(report CarrierReport) map[string]string {
	m := make(map[string]string, len(report.Carriers))
	for _, c := range report.Carriers {
		m[c.RawRole] = c.Role
	}
	return m
}

// reportMatchesRoles checks paired report headers against the current named carrier set.
func reportMatchesRoles(header bool, lte, nr int, roles map[string]string) bool {
	if !header {
		return true
	}
	for role := range roles {
		if strings.HasPrefix(role, "NR ") {
			nr--
		} else if strings.HasPrefix(role, "LTE ") {
			lte--
		}
	}
	return lte == 0 && nr == 0
}
