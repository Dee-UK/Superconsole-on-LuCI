package cellular

import (
	"net"
	"net/netip"
	"regexp"

	"modemctl/session"
)

var wanDevice = regexp.MustCompile(`^ccmni[0-9]+$`)

// mode3Session converts a live primary-context observation from the vendor
// owner. The caller supplies the common owner's identity and live device MTU.
func mode3Session(id string, mtu int, observed map[string]any) (session.Session, *session.Error) {
	return carrierSession(id, session.ModePassthrough, mtu, observed)
}

// Routed point-to-point leases need not satisfy a downstream DHCP subnet.
func carrierSession(id, mode string, mtu int, observed map[string]any) (session.Session, *session.Error) {
	result := session.Session{
		Schema: session.Version, ID: id, Mode: mode,
		State: "disconnected", StatusSource: "live", DNS: []string{},
	}
	cid, err := number(observed["cid"])
	if err != nil || cid != 1 {
		return session.Session{}, session.Errorf("unsupported", false, true, "mode-3 requires the primary cellular context")
	}
	switch text(observed["connect_status"]) {
	case "disconnected", "connecting", "ipv4_connecting", "disconnecting":
		return result, session.CheckSession(result)
	case "ipv4_connected", "ipv4_ipv6_connected":
	default:
		return session.Session{}, session.Errorf("runtime_not_ready", true, false, "IPv4 cellular status is unavailable")
	}

	result.Interface = text(observed["ipv4_dev_name"])
	if !wanDevice.MatchString(result.Interface) {
		return session.Session{}, session.Errorf("bad_interface", true, false, "mode-3 carrier interface is unavailable")
	}
	mask := net.ParseIP(text(observed["ipv4_netmask"])).To4()
	prefix, bits := net.IPMask(mask).Size()
	if bits != 32 || (mode == session.ModePassthrough && (prefix < 1 || prefix > 30)) {
		return session.Session{}, session.Errorf("no_address", true, false, "invalid carrier netmask for the selected mode")
	}
	result.State, result.MTU = "connected", mtu
	address, addressErr := netip.ParseAddr(text(observed["ipv4_address"]))
	if addressErr != nil || !address.Is4() || !address.IsGlobalUnicast() {
		return session.Session{}, session.Errorf("no_address", true, false, "invalid carrier IPv4 address")
	}
	result.IPv4 = &session.IPv4{
		Address: address.String(), PrefixLength: prefix,
	}
	if mode == session.ModePassthrough {
		result.Handoff = &session.IPv4Handoff{
			Gateway: text(observed["ipv4_gateway"]), GatewayPrefixLength: 32,
			DHCPPrefixLength: prefix,
		}
	} else {
		gateway := text(observed["ipv4_gateway"])
		if gateway != "" && gateway != "0" && gateway != "0.0.0.0" {
			ip, err := netip.ParseAddr(gateway)
			if err != nil || !ip.Is4() || !ip.IsGlobalUnicast() {
				return session.Session{}, session.Errorf("no_address", true, false, "invalid carrier IPv4 gateway")
			}
			result.IPv4.Gateway = ip.String()
		}
	}
	for _, key := range []string{"ipv4_dns_prefer", "ipv4_dns_standby"} {
		a, err := netip.ParseAddr(text(observed[key]))
		if err == nil && a.Is4() && a.IsGlobalUnicast() &&
			(len(result.DNS) == 0 || result.DNS[0] != a.String()) {
			result.DNS = append(result.DNS, a.String())
		}
	}
	return result, session.CheckSession(result)
}
