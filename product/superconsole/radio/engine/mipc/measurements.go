// Package mipc decodes records from the native MIPC reader.
package mipc

import (
	"errors"
	"fmt"
	"strconv"
	"strings"

	"modemctl/measurement"
)

// NR rows use the 3GPP NR encodings (TS 38.133: SS-RSRP 0..127 from -156 dBm, SS-RSRQ
// and SS-SINR in 0.5 dB steps from -43 and -23 dB); LTE rows the LTE ones (-140 dBm,
// -20 dB). Observed on nsmith1979's ER701 (8 Dec 2026): an n78 PSCell decoded with the LTE
// offsets read -81 dBm / 12 dB / 16.5 dB while its RX paths read -99..-103 dBm,
// -11 dB and 10..14 dB; the NR offsets give -97 dBm / -11 dB / 13.5 dB.
func caEncodedRSRP(raw int, rat string) *float64 {
	if raw == -255 || raw == 255 {
		return nil
	}
	value := float64(raw)
	if raw >= 0 && raw <= 127 {
		if rat == "NR" {
			value = float64(raw - 156)
		} else {
			value = float64(raw - 140)
		}
	}
	if value < -200 || value > -20 {
		return nil
	}
	return &value
}

func caEncodedRSRQ(raw int, rat string) *float64 {
	if rat == "NR" {
		return nrHalfDB(raw, -43)
	}
	return caEncodedHalfDB(raw)
}

func caEncodedSINR(raw int, rat string) *float64 {
	if rat == "NR" {
		return nrHalfDB(raw, -23)
	}
	return caEncodedHalfDB(raw)
}

// nrHalfDB decodes an NR 0..127 half-dB code from its floor.
func nrHalfDB(raw int, floor float64) *float64 {
	if raw < 0 || raw > 127 {
		return nil
	}
	value := float64(raw)/2 + floor
	return &value
}

func caEncodedHalfDB(raw int) *float64 {
	if raw == -255 || raw == 255 {
		return nil
	}
	value := float64(raw)
	if raw >= 0 && raw <= 254 {
		value = float64(raw)/2 - 20
	}
	if value < -50 || value > 110 {
		return nil
	}
	return &value
}

func caLiteralDB(raw int) *float64 {
	if raw == -255 || raw == 255 || raw < -200 || raw > 100 {
		return nil
	}
	value := float64(raw)
	return &value
}

func caAvailableMetric(raw int) *int {
	if raw == 0 || raw == 255 || raw == -255 {
		return nil
	}
	value := raw
	return &value
}

func ParseMeasurements(raw string) (measurement.Report, error) {
	var report measurement.Report
	done := false
	seen := map[string]bool{}
	for _, line := range strings.Split(strings.ReplaceAll(raw, "\r", ""), "\n") {
		line = strings.TrimSpace(line)
		if line == "" || strings.HasPrefix(line, "libtrm_") {
			continue
		}
		fields := strings.Split(line, "\t")
		if done {
			return measurement.Report{}, errors.New("unexpected row after MIPC completion")
		}
		if fields[0] == "DONE" {
			if len(fields) != 3 {
				return measurement.Report{}, errors.New("invalid MIPC CA completion record")
			}
			lte, e1 := strconv.Atoi(fields[1])
			nr, e2 := strconv.Atoi(fields[2])
			if e1 != nil || e2 != nil || lte != report.LTECarrierCount || nr != report.NRCarrierCount {
				return measurement.Report{}, errors.New("MIPC CA completion count mismatch")
			}
			done = true
			continue
		}
		if fields[0] != "LTE_V1" && fields[0] != "LTE" && fields[0] != "NR_V1" && fields[0] != "NR" {
			return measurement.Report{}, fmt.Errorf("unexpected MIPC CA record %q", line)
		}
		minimum := 10
		if fields[0] == "LTE_V1" {
			minimum = 11
		} else if strings.HasPrefix(fields[0], "NR") {
			minimum = 16
		}
		if len(fields) != minimum {
			return measurement.Report{}, fmt.Errorf("invalid %s MIPC CA record", fields[0])
		}
		integer := func(index int) (int, error) {
			value, err := strconv.Atoi(strings.TrimSpace(fields[index]))
			if err != nil {
				return 0, fmt.Errorf("invalid %s field %d", fields[0], index)
			}
			return value, nil
		}
		cellIndex, err := integer(2)
		if err != nil || cellIndex < 0 || cellIndex > 31 {
			return measurement.Report{}, errors.New("invalid MIPC CA cell index")
		}
		pathLoss, err1 := integer(4)
		rank, err2 := integer(5)
		rsrp, err3 := integer(6)
		rsrq, err4 := integer(7)
		sinr, err5 := integer(8)
		rssi, err6 := integer(9)
		if err1 != nil || err2 != nil || err3 != nil || err4 != nil || err5 != nil || err6 != nil {
			return measurement.Report{}, errors.New("invalid MIPC CA measurement value")
		}
		rat := "LTE"
		if strings.HasPrefix(fields[0], "NR") {
			rat = "NR"
		}
		role := rat + " PCC"
		if cellIndex != 0 {
			role = fmt.Sprintf("%s SCC %d", rat, cellIndex)
		}
		// Legacy list rows carry the array ordinal where V1 carries a cell index.
		// Use a named legacy SCC when provided. An ordinal alone cannot bind it.
		if fields[0] == rat && cellIndex != 0 {
			name := strings.TrimSpace(fields[3])
			suffix, ok := strings.CutPrefix(name, rat+" SCC ")
			index, e := strconv.Atoi(suffix)
			if !ok || e != nil || index < 1 || index > 31 {
				role = ""
			} else {
				role = name
			}
		}
		if role != "" && seen[role] {
			return measurement.Report{}, errors.New("duplicate MIPC CA role")
		}
		seen[role] = true
		if rat == "NR" {
			report.NRCarrierCount++
		} else {
			report.LTECarrierCount++
		}
		report.Carriers = append(report.Carriers, measurement.Carrier{
			RAT: rat, RawRole: role, Role: role,
			Signal: measurement.Signal{PathLossDB: caAvailableMetric(pathLoss), Rank: caAvailableMetric(rank),
				RSRPDBm: caEncodedRSRP(rsrp, rat), RSRQDB: caEncodedRSRQ(rsrq, rat),
				SINRDB: caEncodedSINR(sinr, rat), RSSIDBm: caLiteralDB(rssi)},
		})
	}
	if !done {
		return measurement.Report{}, errors.New("incomplete MIPC CA measurement response")
	}
	return report, nil
}
