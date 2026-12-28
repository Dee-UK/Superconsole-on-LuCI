package mipc

import (
	"errors"
	"strconv"
	"strings"

	"modemctl/measurement"
	"modemctl/mtkphy"
)

// Native per-serving-cell coordinates remain independent of PHY allocation.
func ParseChannels(raw string) (measurement.CarrierReport, error) {
	var r measurement.CarrierReport
	done := false
	seen := map[string]bool{}
	for _, line := range strings.Split(strings.TrimSpace(raw), "\n") {
		f := strings.Split(strings.TrimSpace(line), "\t")
		if f[0] == "DONE" {
			if len(f) != 2 {
				return r, errors.New("bad channel completion")
			}
			n, e := strconv.Atoi(f[1])
			if e != nil || n != len(r.Carriers) {
				return r, errors.New("channel count mismatch")
			}
			done = true
			continue
		}
		if len(f) != 8 || f[0] != "CHANNEL" || (f[1] != "LTE" && f[1] != "NR") {
			return r, errors.New("bad channel row")
		}
		v := make([]int, 6)
		for i := range v {
			n, e := strconv.Atoi(f[i+2])
			if e != nil || n < 0 {
				return r, errors.New("bad channel value")
			}
			v[i] = n
		}
		if v[0] > 31 || v[2] < 1 || v[2] > 1024 || v[3] > 1007 || v[4] > 3279165 {
			return r, errors.New("invalid channel identity")
		}
		key := f[1] + "/" + f[2]
		if seen[key] {
			return r, errors.New("duplicate channel")
		}
		seen[key] = true
		c := measurement.CarrierDetail{RAT: f[1], Band: v[2], PCI: v[3], ARFCN: v[4], DLBandwidthCode: v[5]}
		c.Role = c.RAT + "_PCC"
		c.RawRole = c.RAT + " PCC"
		if v[0] != 0 {
			state := v[1]
			c.StatusCode = &state
			c.Role = c.RAT + "_SCC" + f[2]
			c.RawRole = c.RAT + " SCC " + f[2]
		}
		c.DLBandwidthMHz = mtkphy.CarrierBandwidthMHz(c.RAT, v[5])
		if c.RAT == "LTE" {
			r.LTECarrierCount++
		} else {
			r.NRCarrierCount++
		}
		r.Carriers = append(r.Carriers, c)
	}
	if !done || len(r.Carriers) > 64 {
		return r, errors.New("incomplete channels")
	}
	return r, nil
}
