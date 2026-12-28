package t830

import (
	"errors"
	"regexp"
	"strings"

	"modemctl/measurement"
	"modemctl/mtkphy"
)

type currentCA = measurement.CarrierReport
type caCarrier = measurement.CarrierDetail

// Keep transport completion checks here; the MediaTek record format is shared.
var caComplete = regexp.MustCompile(`(?m)^OK\s*$`)
var caHeader = regexp.MustCompile(`(?m)^\+EDMFAPP:\s*6\s*,\s*4\s*,\s*[0-9]+\s*,`)

func parseCurrentCA(raw string) (currentCA, error) {
	var out currentCA
	if strings.Contains(raw, "ERROR") || !caComplete.MatchString(strings.TrimSpace(raw)) || !caHeader.MatchString(raw) {
		return out, errors.New("incomplete or failed EDMFAPP 6,4 response")
	}
	report, err := mtkphy.ParseCarrierReport(raw)
	if err != nil {
		return out, err
	}
	if len(report.Carriers) == 0 {
		return out, errors.New("EDMFAPP 6,4 contained no carrier records")
	}
	return report, nil
}

func caSignal(c caCarrier, cells []radioCell) (*float64, *float64) {
	if c.RSRPDBm != nil || c.RSRQDB != nil {
		return c.RSRPDBm, c.RSRQDB
	}
	for _, cell := range cells {
		if cell.Serving && cell.RAT == c.RAT && cell.ARFCN == c.ARFCN && cell.PCI == c.PCI {
			return cell.RSRP, cell.RSRQ
		}
	}
	return nil, nil
}
