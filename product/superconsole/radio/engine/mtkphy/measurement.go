package mtkphy

import (
	"encoding/csv"
	"errors"
	"fmt"
	"strings"

	"modemctl/measurement"
)

// MeasurementReport holds serving-carrier measurements from EDMFAPP 6,10.
type MeasurementReport = measurement.Report
type MeasurementDetail = measurement.Carrier

// lteRSRPRangeDecode converts a raw EDMFAPP 6,10 field into the real 3GPP
// RSRP-Range dBm value it encodes (`value - 140`), or nil for the ±255
// unavailable sentinel.
func lteRSRPRangeDecode(raw int) *float64 {
	v := availableInt(raw)
	if v == nil {
		return nil
	}
	rsrp := float64(*v - 140)
	return &rsrp
}

// rsrqRangeDecode converts a raw EDMFAPP 6,10 field into the real 3GPP
// RSRQ-Range dB value it encodes (`value/2 - 19.5`), or nil for ±255.
func rsrqRangeDecode(raw int) *float64 {
	v := availableInt(raw)
	if v == nil {
		return nil
	}
	rsrq := float64(*v)/2 - 19.5
	return &rsrq
}

// sinrRangeDecode converts a raw EDMFAPP 6,10 field into the real 3GPP
// SINR-Range dB value it encodes (`value/2 - 23`), or nil for ±255. This is
// the same IE used by both LTE field 5 and NR field 11.
func sinrRangeDecode(raw int) *float64 {
	v := availableInt(raw)
	if v == nil {
		return nil
	}
	sinr := float64(*v)/2 - 23
	return &sinr
}

// ParseMeasurementReport uses the P35 serving-range calibration.
func ParseMeasurementReport(raw string) (MeasurementReport, error) {
	return parseMeasurementReport(raw, 157, 43.5, false)
}

// ParseLegacyMeasurementReport retains the T750 serving-range convention and
// the short RG500L records which omit the final RSSI field.
func ParseLegacyMeasurementReport(raw string) (MeasurementReport, error) {
	return parseMeasurementReport(raw, 156, 43, true)
}

func literalPower(raw int) *float64 {
	if availableInt(raw) == nil {
		return nil
	}
	v := float64(raw)
	return &v
}

func parseMeasurementReport(raw string, rsrpOffset, rsrqOffset float64, short bool) (MeasurementReport, error) {
	report := MeasurementReport{RawResponse: raw}
	seen := map[string]bool{}
	var lte, nr int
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
			return report, fmt.Errorf("decode EDMFAPP 6,10 record: %w", err)
		}
		if len(fields) < 3 || strings.TrimSpace(fields[0]) != "6" || strings.TrimSpace(fields[1]) != "10" {
			continue
		}
		if !strings.Contains(fields[2], "PCC") && !strings.Contains(fields[2], "SCC") {
			if report.HeaderPresent || len(fields) != 4 {
				return report, errors.New("incomplete EDMFAPP 6,10 header")
			}
			report.HeaderPresent = true
			report.LTECarrierCount, err = parseCarrierInt(fields, 2, "LTE carrier count")
			if err != nil {
				return report, err
			}
			report.NRCarrierCount, err = parseCarrierInt(fields, 3, "NR carrier count")
			if err != nil {
				return report, err
			}
			continue
		}

		rawRole := strings.TrimSpace(fields[2])
		if seen[rawRole] || !carrierRole.MatchString(rawRole) {
			return MeasurementReport{}, fmt.Errorf("invalid or repeated carrier role %q", rawRole)
		}
		seen[rawRole] = true
		detail := MeasurementDetail{RawRole: rawRole}
		if strings.HasPrefix(rawRole, "NR") {
			nr++
			detail.RAT = "NR"
		} else if strings.HasPrefix(rawRole, "LTE") {
			lte++
			detail.RAT = "LTE"
		} else {
			return report, fmt.Errorf("unknown EDMFAPP 6,10 RAT in %q", rawRole)
		}
		detail.Role = rawRole

		var values []int
		for i := 3; i < len(fields); i++ {
			value, err := parseCarrierInt(fields, i, fmt.Sprintf("raw field %d", i-2))
			if err != nil {
				return report, err
			}
			values = append(values, value)
		}
		detail.RawValues = values

		switch {
		case detail.RAT == "LTE" && (len(values) == 7 || short && len(values) == 6):
			detail.PathLossDB = availableInt(values[0])
			detail.Rank = availableInt(values[1])
			detail.RSRPDBm = lteRSRPRangeDecode(values[2])
			detail.RSRQDB = rsrqRangeDecode(values[3])
			detail.SINRDB = sinrRangeDecode(values[4])
			detail.RSSIDBm = literalPower(values[5])
			if len(values) > 6 {
				detail.RSSISecondaryDBm = availableInt(values[6])
			}
		case detail.RAT == "NR" && (len(values) == 13 || short && len(values) == 12):
			if values[0] > 0 {
				detail.PathLossDB = availableInt(values[0])
			}
			detail.Rank = availableInt(values[1])
			if code := values[3]; code >= 0 && code <= 127 {
				rsrp := float64(code) - rsrpOffset
				detail.RSRPDBm = &rsrp
			}
			if code := values[4]; code >= 0 && code <= 127 {
				rsrq := float64(code)/2 - rsrqOffset
				detail.RSRQDB = &rsrq
			}
			// Beam zero is a valid SSB index. 255 means unavailable.
			if beam := values[5]; beam >= 0 && beam <= 63 {
				detail.SSBBestBeamID = &beam
			}
			detail.SSBSNRAverage = availableInt(values[6])
			detail.SSBRSRPAverage = availableInt(values[7])
			detail.TRSSNRAverage = availableInt(values[8])
			detail.TRSRSRPAverage = availableInt(values[9])
			detail.SINRDB = sinrRangeDecode(values[10])
			detail.RSSIDBm = literalPower(values[11])
			if len(values) > 12 {
				detail.RSSISecondaryDBm = availableInt(values[12])
			}
		default:
			return report, fmt.Errorf("EDMFAPP 6,10 record %q has %d fields, want 7 (LTE) or 13 (NR)", rawRole, len(values))
		}
		report.Carriers = append(report.Carriers, detail)
	}
	if report.HeaderPresent && (lte != report.LTECarrierCount || nr != report.NRCarrierCount) {
		return MeasurementReport{}, errors.New("measurement rows disagree with topology header")
	}
	if len(report.Carriers) == 0 {
		return report, errors.New("modem response contained no EDMFAPP 6,10 carrier records")
	}
	return report, nil
}

// RelabelMeasurements rewrites each 6,10 record's role from the
// modem's raw internal name to the 6,4 carrier report's canonical
// sequential name, the same exact-string correlation RelabelRXPaths uses
// for 6,9.
func RelabelMeasurements(report *MeasurementReport, canon map[string]string) {
	if !reportMatchesRoles(report.HeaderPresent, report.LTECarrierCount, report.NRCarrierCount, canon) {
		report.Carriers = nil
		return
	}
	current := report.Carriers[:0]
	for _, row := range report.Carriers {
		if name, ok := canon[row.RawRole]; ok {
			row.Role = name
			current = append(current, row)
		}
	}
	report.Carriers = current
}
