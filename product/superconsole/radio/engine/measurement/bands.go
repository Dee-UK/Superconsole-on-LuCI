package measurement

// downlinkOnly lists the 3GPP supplemental-downlink bands in use on these modems.
// These bands have no physical uplink.
var downlinkOnly = map[string]map[int]bool{
	"LTE": {29: true, 32: true, 67: true, 69: true, 75: true, 76: true},
	"NR":  {29: true, 67: true, 75: true, 76: true},
}

// DownlinkOnly reports whether a band has no uplink.
func DownlinkOnly(rat string, band int) bool { return downlinkOnly[rat][band] }
