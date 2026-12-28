package y5

import (
	"fmt"
	"strconv"

	"modemctl/mtkphy"
)

type carrierReport = mtkphy.CarrierReport
type carrierDetail = mtkphy.CarrierDetail

var parseCarrierReport = mtkphy.ParseCarrierReport
var canonicalRoleMap = mtkphy.CanonicalRoleMap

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

func carrierRate(v *float64) string {
	if v == nil {
		return "-"
	}
	return fmt.Sprintf("%.1f Mbps", *v)
}

func carrierPower(v *int) string {
	if v == nil {
		return "-"
	}
	return fmt.Sprintf("%d dBm", *v)
}
