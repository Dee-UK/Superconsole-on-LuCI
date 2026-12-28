// Read-only T830 modem sampling; native OpenWrt retains network ownership.
package t830

import (
	"context"
	"encoding/csv"
	"encoding/json"
	"errors"
	"fmt"
	"os/exec"
	"strconv"
	"strings"
	"time"

	"modemctl/contract"
	"modemctl/measurement"
	"modemctl/mipc"
)

type obj = map[string]any

func fp(p *int) *float64 {
	if p == nil {
		return nil
	}
	v := float64(*p)
	return &v
}
func makeStatus(raw map[string]string, now int64) obj {
	cells, err := parseGTCCINFO(raw["serving"])
	var registration struct {
		Registration *int   `json:"registration"`
		RAT          int    `json:"rat"`
		CellID       uint64 `json:"cell_id"`
		TAC          uint32 `json:"tac"`
	}
	nativeRegistration := json.Unmarshal([]byte(raw["serving"]), &registration) == nil && registration.Registration != nil && *registration.Registration >= 0 && *registration.Registration <= 10
	if err != nil && !nativeRegistration {
		return obj{"version": 2, "ok": false, "error": obj{"code": "serving_read_unavailable"}}
	}
	serving := []any{}
	carriers := []any{}
	plmn := ""
	mode := "No service"
	lte, nr := false, false
	var enb any
	var tac, cellID string
	for _, c := range cells {
		if c.Serving {
			serving = append(serving, obj{"rat": c.RAT, "band": c.Band, "channel": c.ARFCN, "pci": c.PCI, "rsrp": c.RSRP, "rsrq": c.RSRQ, "sinr": nil})
			plmn = c.PLMN
			if c.RAT == "LTE" {
				tac, cellID = c.TAC, c.CellID
				if eci, e := strconv.ParseUint(c.CellID, 16, 28); e == nil {
					enb = eci >> 8
				}
			}
			lte = lte || c.RAT == "LTE"
			nr = nr || c.RAT == "NR"
		}
	}
	if lte {
		mode = "LTE"
	}
	if nr {
		mode = "5G SA"
	}
	if lte && nr {
		mode = "5G NSA"
	}
	report, caErr := parseCurrentCA(raw["carriers"])
	phyAvailable := caErr == nil
	if caErr != nil {
		if fallback, e := mipc.ParseChannels(raw["channels"]); e == nil && len(fallback.Carriers) > 0 {
			report = fallback
			caErr = nil
		}
	}
	if nativeRegistration && (*registration.Registration == 1 || *registration.Registration == 5 || *registration.Registration == 9 || *registration.Registration == 10) {
		for _, c := range report.Carriers {
			if c.StatusCode == nil {
				serving = append(serving, obj{"rat": c.RAT, "band": c.BandLabel(), "channel": c.ARFCN, "pci": c.PCI, "rsrp": nil, "rsrq": nil, "sinr": nil})
				lte = lte || c.RAT == "LTE"
				nr = nr || c.RAT == "NR"
			}
		}
		if lte {
			mode = "LTE"
		}
		if nr {
			mode = "5G SA"
		}
		if lte && nr {
			mode = "5G NSA"
		}
		if lte && registration.CellID > 0 && registration.CellID < 1<<28 {
			enb = registration.CellID >> 8
			tac = fmt.Sprintf("%X", registration.TAC)
			cellID = fmt.Sprintf("%X", registration.CellID)
		}
	}

	measurementErr := applyMeasurementReply(&report, raw["measurements"])
	var paths map[string][]measurement.ReceivePath
	var pathErr error
	if caErr == nil {
		paths, pathErr = currentPaths(raw["paths"], report)
	}
	var configured, scheduled float64
	completeWidths, completeScheduled := caErr == nil, caErr == nil
	if caErr == nil && len(report.Carriers) <= 13 {
		for _, c := range report.Carriers {
			rsrp, rsrq := caSignal(c, cells)
			sinr := c.SINRDB
			for _, p := range paths[c.Role] {
				if p.RX == 0 && rsrp == nil {
					rsrp, rsrq, sinr = fp(p.RSRP), fp(p.RSRQ), fp(p.SNR)
				}
			}
			row := contract.Carrier{Role: c.RawRole, RAT: c.RAT, Band: c.BandLabel(), Channel: &c.ARFCN, PCI: &c.PCI,
				BandwidthMHz: c.DLBandwidthMHz, RSRP: rsrp, RSRQ: rsrq, SINR: sinr, RSSI: c.RSSIDBm}
			topologySource := "EDMFAPP 6,4"
			if !phyAvailable {
				topologySource = "MIPC cell band/bandwidth"
			}
			row.ApplyMeasurement(c, paths[c.Role], phyAvailable, topologySource)
			if phyAvailable {
				nrSchedulingFromChange(&row, c, now)
			}
			carriers = append(carriers, row)
			scheduling := row.Scheduling.State
			if c.DLBandwidthMHz != nil {
				configured += *c.DLBandwidthMHz
				if scheduling == "observed" {
					scheduled += *c.DLBandwidthMHz
				}
			} else {
				completeWidths = false
			}
			if scheduling == "unknown" {
				completeScheduled = false
			}
			for _, v := range serving {
				s := v.(obj)
				if s["rat"] == c.RAT && s["channel"] == c.ARFCN && s["pci"] == c.PCI {
					s["rsrp"], s["rsrq"], s["sinr"] = rsrp, rsrq, sinr
				}
			}
		}
	}
	if caErr != nil {
		for _, c := range cells {
			if c.Serving {
				carriers = append(carriers, obj{"role": c.RAT + " PCC", "rat": c.RAT, "band": c.Band, "channel": c.ARFCN, "pci": c.PCI, "rsrp": c.RSRP, "rsrq": c.RSRQ, "activation": obj{"state": "primary", "code": nil}, "scheduling": obj{"state": "unknown"}})
			}
		}
	}
	var total, active any
	if completeWidths {
		total = configured
	}
	if completeWidths && completeScheduled {
		active = scheduled
	}
	operator := obj{"plmn": plmn}
	for _, line := range strings.Split(raw["operator"], "\n") {
		line = strings.TrimSpace(line)
		if strings.HasPrefix(line, "+COPS:") {
			r := csv.NewReader(strings.NewReader(strings.TrimSpace(strings.TrimPrefix(line, "+COPS:"))))
			f, e := r.Read()
			if e == nil && len(f) >= 3 {
				if f[1] == "2" {
					operator["plmn"] = f[2]
				} else {
					operator["name"] = f[2]
				}
			}
		}
	}
	connection := "no_service"
	nativeRegistered := nativeRegistration && (*registration.Registration == 1 || *registration.Registration == 5 || *registration.Registration == 9 || *registration.Registration == 10)
	if len(serving) > 0 || nativeRegistered {
		connection = "registered"
		if mode == "No service" {
			mode = "Unknown"
			if registration.RAT == 0x1000 || registration.RAT == 0x2000 || registration.RAT == 0x4000 || registration.RAT == 7 {
				mode = "LTE"
			}
		}
	}
	warnings := []string{}
	if caErr != nil {
		warnings = append(warnings, "Carrier aggregation details unavailable")
	}
	if measurementErr != nil {
		warnings = append(warnings, "Per-carrier measurements unavailable")
	}
	if pathErr != nil {
		warnings = append(warnings, "Receive-path measurements unavailable")
	}
	measurementSource := "MIPC1277"
	if strings.Contains(raw["measurements"], "+EDMFAPP:") {
		measurementSource = "EDMFAPP6,10"
	}
	return obj{"version": 2, "ok": true, "read_only": true, "provider": Provider, "value": obj{"observed_at": now, "enb": enb, "tac": tac, "cell_id": cellID, "sources": []string{"MIPC_GET_PS", "MIPC_CELL_BAND_BANDWIDTH", "EDMFAPP6,4", measurementSource, "EDMFAPP6,9"}, "native_registration": registration.Registration, "mode": mode, "connection": connection, "operator": operator, "serving": serving, "carriers": carriers, "phy_sampled": phyAvailable, "bandwidth": obj{"configured_mhz": total, "scheduled_mhz": active}, "warnings": warnings}}
}
func readRadio(ctx context.Context, run func(context.Context, string) (string, error)) obj {
	raw := map[string]string{}
	statuses := obj{}
	for _, name := range []string{"serving", "channels", "carriers", "measurements", "paths", "operator"} {
		s, e := run(ctx, name)
		state := "ok"
		code := 0
		if e != nil {
			state = "unavailable"
			var exit *exec.ExitError
			if errors.As(e, &exit) {
				code = exit.ExitCode()
			} else {
				code = -1
			}
		} else if strings.Contains(s, "ERROR") {
			state = "modem_rejected"
		}
		statuses[name] = obj{"state": state, "exit_code": code, "bytes": len(s)}
		if state == "ok" {
			raw[name] = s
		}
		if name == "serving" && state != "ok" {
			break
		}
	}
	reply := makeStatus(raw, time.Now().Unix())
	reply["query_status"] = statuses
	return reply
}
