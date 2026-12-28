//go:build operatortool

package mc7510

import (
	"errors"
	"fmt"
	"strconv"
	"strings"

	"modemctl/mtkphy"
)

// The EDMFAPP parsers live in modemctl/mtkphy. These names keep the driver and
// its recovered tests unchanged until R1 removes the display helpers below.
type (
	carrierReport            = mtkphy.CarrierReport
	carrierDetail            = mtkphy.CarrierDetail
	carrierMeasurementReport = mtkphy.MeasurementReport
	carrierMeasurementDetail = mtkphy.MeasurementDetail
	rxPathReport             = mtkphy.RXPathReport
	rxPathDetail             = mtkphy.RXPathDetail
	epbseCapabilities        = mtkphy.LTEBandMasks
	epbsehCapabilities       = mtkphy.HybridBandMasks
)

var (
	canonicalRoleMap              = mtkphy.CanonicalRoleMap
	parseCarrierMeasurementReport = mtkphy.ParseMeasurementReport
	relabelCarrierMeasurements    = mtkphy.RelabelMeasurements
	parseRXPathReport             = mtkphy.ParseRXPathReport
	relabelRXPaths                = mtkphy.RelabelRXPaths
	parseEPBSE                    = mtkphy.ParseEPBSE
	parseEPBSEH                   = mtkphy.ParseEPBSEH
	decodePackedBandMask          = mtkphy.DecodePackedBandMask
	allHexOnes                    = mtkphy.AllHexOnes
)

// parseCarrierReport keeps this driver's rule that a report with no carriers is
// an error. mtkphy treats it as a valid modem state, as the Y5 driver does.
func parseCarrierReport(raw string) (carrierReport, error) {
	report, err := mtkphy.ParseCarrierReport(raw)
	if err == nil && len(report.Carriers) == 0 {
		return report, errors.New("modem response contained no EDMFAPP carrier records")
	}
	return report, err
}

func carrierValue(v *int) string {
	if v == nil {
		return "-"
	}
	return strconv.Itoa(*v)
}

func carrierBandwidth(v *float64, code int) string {
	if v == nil {
		if code == 255 || code == -255 {
			return "-"
		}
		return fmt.Sprintf("code-%d", code)
	}
	return fmt.Sprintf("%gMHz", *v)
}

// measurementForRole finds the (already relabelled) 6,10 record for one
// canonical carrier role, or nil if none was reported.
func measurementForRole(measurements []carrierMeasurementDetail, role string) *carrierMeasurementDetail {
	for i := range measurements {
		if measurements[i].Role == role {
			return &measurements[i]
		}
	}
	return nil
}

// Format the supplementary carrier measurements in the operator view.
func carrierMeasurementSuffix(m *carrierMeasurementDetail) string {
	if m == nil {
		return ""
	}
	if m.RAT == "LTE" {
		if m.PathLossDB == nil {
			return ""
		}
		return fmt.Sprintf("  DL Path Loss: %ddB", *m.PathLossDB)
	}
	var parts []string
	if m.PathLossDB != nil && !strings.Contains(m.Role, "SCC") {
		parts = append(parts, fmt.Sprintf("DL Path Loss (exp.): %ddB", *m.PathLossDB))
	}
	if m.TRSSNRAverage != nil {
		parts = append(parts, fmt.Sprintf("TRS SNR average (raw): %d", *m.TRSSNRAverage))
	}
	if len(parts) == 0 {
		return ""
	}
	return "  " + strings.Join(parts, "  ")
}
