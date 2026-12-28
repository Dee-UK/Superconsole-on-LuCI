package t830

import (
	"errors"
	"strings"

	"modemctl/measurement"
	"modemctl/mipc"
	"modemctl/mtkphy"
)

// Older runtime readers return the MIPC table. Current AT rows bind by modem role.
func applyMeasurementReply(report *currentCA, raw string) error {
	var rows measurement.Report
	var err error
	if strings.Contains(raw, "+EDMFAPP:") {
		if !caComplete.MatchString(strings.TrimSpace(raw)) || strings.Contains(raw, "ERROR") {
			return errors.New("incomplete EDMFAPP 6,10 response")
		}
		rows, err = mtkphy.ParseMeasurementReport(raw)
		if err == nil && (rows.LTECarrierCount != report.LTECarrierCount || rows.NRCarrierCount != report.NRCarrierCount) {
			return errors.New("measurement topology changed")
		}
	} else {
		rows, err = mipc.ParseMeasurements(raw)
	}
	if err != nil {
		return err
	}
	report.Apply(rows)
	return nil
}
