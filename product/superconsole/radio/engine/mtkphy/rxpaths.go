package mtkphy

import (
	"encoding/csv"
	"errors"
	"fmt"
	"strconv"
	"strings"

	"modemctl/measurement"
)

type RXPathReport struct {
	HeaderPresent   bool           `json:"-"`
	LTECarrierCount int            `json:"lte_carrier_count"`
	NRCarrierCount  int            `json:"nr_carrier_count"`
	Paths           []RXPathDetail `json:"paths"`
	RawResponse     string         `json:"-"`
}

type RXPathDetail struct {
	Role            string `json:"role"`
	RawRole         string `json:"-"`
	RAT             string `json:"rat"`
	RX              int    `json:"rx"`
	RSRPDBm         *int   `json:"rsrp_dbm,omitempty"`
	RSRPOptionalDBm *int   `json:"rsrp_optional_dbm,omitempty"`
	RFPathID        *int   `json:"rf_path_id,omitempty"`
	RSSIDBm         *int   `json:"rssi_dbm,omitempty"`
	SNRDB           *int   `json:"snr_db,omitempty"`
	RSRQDB          *int   `json:"rsrq_db,omitempty"`
	RawValues       []int  `json:"-"`
}

func ParseRXPathReport(raw string) (RXPathReport, error) {
	return parseRXPathReport(raw, false)
}

func parseRXPathReport(raw string, legacy bool) (RXPathReport, error) {
	report := RXPathReport{RawResponse: raw}
	seen := map[string]bool{}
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
			return report, fmt.Errorf("decode EDMFAPP 6,9 record: %w", err)
		}
		if len(fields) < 3 || strings.TrimSpace(fields[0]) != "6" || strings.TrimSpace(fields[1]) != "9" {
			continue
		}
		if !strings.Contains(fields[2], " RX") {
			if report.HeaderPresent || len(fields) != 4 {
				return report, errors.New("incomplete EDMFAPP 6,9 header")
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
		rxAt := strings.LastIndex(rawRole, " RX")
		if rxAt < 0 {
			return report, fmt.Errorf("invalid EDMFAPP 6,9 role %q", rawRole)
		}
		rx, err := strconv.Atoi(strings.TrimSpace(rawRole[rxAt+3:]))
		if err != nil || rx < 0 || rx > 7 || (!legacy && rx > 3) {
			return report, fmt.Errorf("invalid receive-path index in %q", rawRole)
		}
		detail := RXPathDetail{RawRole: rawRole, Role: strings.TrimSpace(rawRole[:rxAt]), RX: rx}
		if !carrierRole.MatchString(detail.Role) {
			return report, fmt.Errorf("invalid receive-path role %q", rawRole)
		}
		if strings.HasPrefix(detail.Role, "NR") {
			detail.RAT = "NR"
		} else if strings.HasPrefix(detail.Role, "LTE") {
			detail.RAT = "LTE"
		} else {
			return report, fmt.Errorf("unknown EDMFAPP 6,9 RAT in %q", rawRole)
		}
		for i := 3; i < len(fields); i++ {
			value, err := parseCarrierInt(fields, i, fmt.Sprintf("raw field %d", i-2))
			if err != nil {
				return report, err
			}
			detail.RawValues = append(detail.RawValues, value)
		}
		width := 5
		if detail.RAT == "NR" {
			width = 9
		}
		// RG500L omits the trailing RSRQ. A shorter reply is incomplete.
		if legacy && len(detail.RawValues) == width-1 {
			detail.RawValues = append(detail.RawValues, -255)
		}
		if len(detail.RawValues) != width {
			return report, fmt.Errorf("invalid field count for %q", rawRole)
		}
		// A -255 first field means the receive path is not reporting a usable
		// measurement. Suppress that path consistently in text and JSON output.
		if availableInt(detail.RawValues[0]) == nil {
			continue
		}
		if seen[rawRole] {
			return report, fmt.Errorf("duplicate receive path %q", rawRole)
		}
		seen[rawRole] = true
		detail.RSRPDBm = availableInt(detail.RawValues[0])
		if detail.RAT == "LTE" {
			detail.RFPathID = availableInt(detail.RawValues[1])
			detail.RSSIDBm = availableInt(detail.RawValues[2])
			detail.SNRDB = availableInt(detail.RawValues[3])
			detail.RSRQDB = availableInt(detail.RawValues[4])
		} else {
			// NR fields 3/4 are SSB SNR/RSRP, 5 selects the reference signal,
			// and 6/7 give TRS SNR/RSRP. Field 0 is TAS RSRP.
			detail.RFPathID = availableInt(detail.RawValues[1])
			detail.RSSIDBm = availableInt(detail.RawValues[2])
			if !legacy || detail.RawValues[5] == 1 {
				detail.SNRDB = availableInt(detail.RawValues[6])
				detail.RSRQDB = availableInt(detail.RawValues[8])
			}
			detail.RSRPOptionalDBm = availableInt(detail.RawValues[7])
		}
		report.Paths = append(report.Paths, detail)
	}
	if len(report.Paths) == 0 {
		return report, errors.New("modem response contained no EDMFAPP 6,9 receive-path records")
	}
	return report, nil
}

// RelabelRXPaths rewrites each antenna receive-path's role from the modem's
// raw internal name (e.g. "NR SCC 8") to the carrier report's canonical
// sequential name (e.g. "NR_SCC1"), using the exact string correlation built
// by CanonicalRoleMap. Discard paths without a current named carrier.
func RelabelRXPaths(report *RXPathReport, canon map[string]string) {
	if !reportMatchesRoles(report.HeaderPresent, report.LTECarrierCount, report.NRCarrierCount, canon) {
		report.Paths = nil
		return
	}
	current := report.Paths[:0]
	for _, row := range report.Paths {
		role, _, _ := strings.Cut(row.RawRole, " RX")
		if name, ok := canon[role]; ok {
			row.Role = name
			current = append(current, row)
		}
	}
	report.Paths = current
}

// CarrierPaths joins named paths to the topology from the same collection.
func CarrierPaths(raw string, topology CarrierReport) (map[string][]measurement.ReceivePath, error) {
	rx, err := ParseRXPathReport(raw)
	if err != nil {
		return nil, err
	}
	if rx.LTECarrierCount != topology.LTECarrierCount || rx.NRCarrierCount != topology.NRCarrierCount {
		return nil, errors.New("receive-path topology changed")
	}
	RelabelRXPaths(&rx, CanonicalRoleMap(topology))
	paths := make(map[string][]measurement.ReceivePath)
	for _, p := range rx.Paths {
		if p.RSRPDBm == nil || *p.RSRPDBm >= 0 || *p.RSRPDBm < -200 {
			continue
		}
		paths[p.Role] = append(paths[p.Role], measurement.ReceivePath{RX: p.RX, RSRP: p.RSRPDBm, RSSI: p.RSSIDBm, RSRQ: p.RSRQDB, SNR: p.SNRDB})
	}
	return paths, nil
}
