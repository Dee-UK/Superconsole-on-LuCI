package t830

import (
	"encoding/csv"
	"errors"
	"fmt"
	"regexp"
	"strconv"
	"strings"
)

// radioCell is the subset of Fibocom GTCCINFO that the 1.0.5 firmware has
// proven live. GTCCINFO prints TAC, cell ID, channel and PCI as hexadecimal;
// signal metrics use the 3GPP 27.007 CESQ encodings.
type radioCell struct {
	Serving   bool
	RAT       string
	PLMN      string
	TAC       string
	CellID    string
	ARFCN     int
	PCI       int
	Band      string
	Bandwidth float64
	RSRP      *float64
	RSRQ      *float64
}

func parseHexInt(s string) (int, error) {
	v, err := strconv.ParseUint(strings.TrimSpace(s), 16, 32)
	return int(v), err
}

// encodedRSRP decodes the CESQ-style RSRP code: LTE 0..97 from -140 dBm, NR 0..127 from
// -156 dBm (3GPP; see measurements.go for the hardware observation).
func encodedRSRP(s string, rat string) *float64 {
	n, err := strconv.Atoi(strings.TrimSpace(s))
	if err != nil || n < 0 {
		return nil
	}
	if rat == "NR" {
		if n > 127 {
			return nil
		}
		v := float64(n - 156)
		return &v
	}
	if n > 97 {
		return nil
	}
	v := float64(n - 140)
	return &v
}

// encodedRSRQ decodes the CESQ-style RSRQ code: LTE 0..34 from -19.5 dB, NR 0..127 from
// -43 dB, both in 0.5 dB steps.
func encodedRSRQ(s string, rat string) *float64 {
	n, err := strconv.Atoi(strings.TrimSpace(s))
	if err != nil || n < 0 {
		return nil
	}
	if rat == "NR" {
		if n > 127 {
			return nil
		}
		v := -43 + float64(n)/2
		return &v
	}
	if n > 34 {
		return nil
	}
	v := -19.5 + float64(n)/2
	return &v
}

func lteBandwidth(resourceBlocks int) float64 {
	return map[int]float64{6: 1.4, 15: 3, 25: 5, 50: 10, 75: 15, 100: 20}[resourceBlocks]
}

func lteBandForChannel(n int) string {
	for _, r := range []struct {
		lo, hi int
		band   string
	}{
		{0, 599, "B1"}, {600, 1199, "B2"}, {1200, 1949, "B3"},
		{1950, 2399, "B4"}, {2400, 2649, "B5"}, {2650, 2749, "B6"},
		{2750, 3449, "B7"}, {3450, 3799, "B8"}, {6150, 6449, "B20"},
		{9210, 9659, "B28"}, {9920, 10359, "B32"}, {37750, 38249, "B38"},
		{38650, 39649, "B40"}, {39650, 41589, "B41"}, {41590, 43589, "B42"},
		{43590, 45589, "B43"},
	} {
		if n >= r.lo && n <= r.hi {
			return r.band
		}
	}
	return ""
}

func parseGTCCINFO(raw string) ([]radioCell, error) {
	if strings.Contains(raw, "ERROR") || !regexp.MustCompile(`(?m)^OK\s*$`).MatchString(strings.TrimSpace(raw)) {
		return nil, errors.New("incomplete or failed GTCCINFO response")
	}
	cells := []radioCell{}
	for _, line := range strings.Split(strings.ReplaceAll(raw, "\r", ""), "\n") {
		line = strings.TrimSpace(line)
		if line == "" || line == "OK" || strings.HasPrefix(line, "+GTCCINFO:") || strings.HasSuffix(strings.ToLower(line), "cell:") {
			continue
		}
		r := csv.NewReader(strings.NewReader(line))
		r.TrimLeadingSpace = true
		fields, err := r.Read()
		if err != nil || len(fields) < 12 {
			return nil, fmt.Errorf("malformed GTCCINFO cell row: %q", line)
		}
		state, err1 := strconv.Atoi(strings.TrimSpace(fields[0]))
		ratCode, err2 := strconv.Atoi(strings.TrimSpace(fields[1]))
		if err1 != nil || err2 != nil {
			return nil, fmt.Errorf("malformed GTCCINFO state/RAT: %q", line)
		}
		rat := map[int]string{4: "LTE", 9: "NR", 13: "NR"}[ratCode]
		if rat == "" { // The shared UI currently has no UMTS carrier model.
			continue
		}
		arfcn, err := parseHexInt(fields[6])
		if err != nil {
			return nil, fmt.Errorf("malformed GTCCINFO channel: %q", fields[6])
		}
		pci, err := parseHexInt(fields[7])
		if err != nil {
			return nil, fmt.Errorf("malformed GTCCINFO PCI: %q", fields[7])
		}
		cell := radioCell{Serving: state == 1, RAT: rat, PLMN: strings.TrimSpace(fields[2]) + strings.TrimSpace(fields[3]),
			TAC: strings.ToUpper(strings.TrimSpace(fields[4])), CellID: strings.ToUpper(strings.TrimSpace(fields[5])), ARFCN: arfcn, PCI: pci}
		if cell.Serving {
			if len(fields) < 14 {
				return nil, errors.New("truncated serving-cell record")
			}
			band, bandErr := strconv.Atoi(strings.TrimSpace(fields[8]))
			bw, bwErr := strconv.Atoi(strings.TrimSpace(fields[9]))
			if bandErr == nil {
				switch {
				case rat == "LTE" && band > 100:
					cell.Band = "B" + strconv.Itoa(band-100)
				case rat == "NR" && band >= 5000:
					cell.Band = "N" + strconv.Itoa(band-5000)
				}
			}
			if rat == "LTE" && bwErr == nil {
				cell.Bandwidth = lteBandwidth(bw)
			}
			cell.RSRP, cell.RSRQ = encodedRSRP(fields[11], rat), encodedRSRQ(fields[13], rat)
		} else {
			if rat == "LTE" {
				cell.Band = lteBandForChannel(arfcn)
			}
			cell.RSRP, cell.RSRQ = encodedRSRP(fields[9], rat), encodedRSRQ(fields[11], rat)
		}
		cells = append(cells, cell)
	}
	return cells, nil
}
