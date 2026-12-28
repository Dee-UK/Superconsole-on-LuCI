package mtkphy

import "modemctl/measurement"

// DownlinkOnly reports whether a band has no uplink.
func DownlinkOnly(rat string, band int) bool { return measurement.DownlinkOnly(rat, band) }
