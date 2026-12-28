// Package session is the vendor-independent cellular connection-management contract
// (cellular-session v1, docs/design/CELLULAR-SESSION-CONTRACT.md). superconsole-radiod is
// its only executor: netifd's common 'cellular' protocol asks it for a session and applies
// the result. Backends (Quectel QL data call first; Fibocom, ZTE, AT, QMI, MBIM later)
// implement Backend and are selected by the device profile's "connection" field. Nothing
// in this package names a vendor, command, executable or output format.
package session

import (
	"fmt"
	"net/netip"
	"regexp"
)

// Version is the cellular-session contract version.
const Version = 1

const (
	ModeRouted      = "routed"
	ModePassthrough = "passthrough"
)

// Auth is the authentication requested for a context.
type Auth struct {
	Method   string `json:"method"` // none | pap | chap | pap-chap
	Username string `json:"username,omitempty"`
	Password string `json:"password,omitempty"`
}

// Request asks for one data session. An empty APN asks the backend to provision it
// from the SIM when it can (Capabilities.APNFromSIM).
type Request struct {
	Schema    int    `json:"schema"`
	Mode      string `json:"mode,omitempty"`
	APN       string `json:"apn,omitempty"`
	AttachAPN string `json:"attach_apn,omitempty"`
	IPFamily  string `json:"ip_family,omitempty"` // ipv4 | ipv6 | ipv4v6
	Auth      Auth   `json:"auth"`
	ContextID int    `json:"context_id,omitempty"` // 0: backend default
}

// IPv4 and IPv6 describe addressing the backend reports for the session interface.
type IPv4 struct {
	Address      string `json:"address"`
	PrefixLength int    `json:"prefix_length"`
	Gateway      string `json:"gateway,omitempty"`
}
type IPv6 struct {
	Address      string `json:"address,omitempty"`
	PrefixLength int    `json:"prefix_length,omitempty"`
	Gateway      string `json:"gateway,omitempty"`
	SLAAC        bool   `json:"slaac"`
}

// IPv4Handoff is the address to advertise to one downstream client and its
// on-link gateway. Provider-specific offsets are resolved within the backend.
type IPv4Handoff struct {
	Gateway             string `json:"gateway"`
	GatewayPrefixLength int    `json:"gateway_prefix_length"`
	DHCPPrefixLength    int    `json:"dhcp_prefix_length"`
}

// Session is the state of one data session.
type Session struct {
	Schema       int          `json:"schema"`
	ID           string       `json:"id"`    // opaque to clients
	State        string       `json:"state"` // connected | disconnected
	Interface    string       `json:"interface,omitempty"`
	IPv4         *IPv4        `json:"ipv4,omitempty"`
	IPv6         *IPv6        `json:"ipv6,omitempty"`
	DNS          []string     `json:"dns"`
	MTU          int          `json:"mtu,omitempty"`
	APN          string       `json:"apn,omitempty"`
	APNFromSIM   bool         `json:"apn_from_sim"`
	Mode         string       `json:"mode,omitempty"`
	Handoff      *IPv4Handoff `json:"handoff,omitempty"`
	StatusSource string       `json:"status_source"` // live | cached
}

// Capabilities describes what the selected backend supports.
type Capabilities struct {
	Schema           int      `json:"schema"`
	Backend          string   `json:"backend"`
	Runtime          string   `json:"runtime,omitempty"`
	IPFamilies       []string `json:"ip_families"`
	AuthMethods      []string `json:"auth_methods"`
	APNFromSIM       bool     `json:"apn_from_sim"`
	MultipleContexts bool     `json:"multiple_contexts"`
	LiveStatus       bool     `json:"live_status"`
	MTUReported      bool     `json:"mtu_reported"`
	PassthroughIPv4  bool     `json:"passthrough_ipv4,omitempty"`
}

// Readiness reports runtime discovery and readiness without changing modem state.
type Readiness struct {
	Schema int    `json:"schema"`
	Ready  bool   `json:"ready"`
	Reason string `json:"reason,omitempty"` // an error code when not ready
}

// Error codes (closed set; clients map them to netifd errors).
var Codes = map[string]bool{
	"runtime_unavailable": true, "runtime_not_ready": true, "thermal_stop": true,
	"radio_off": true, "sim_not_ready": true, "sim_pin_locked": true, "sim_puk_locked": true,
	"no_apn": true, "auth_failed": true, "connect_failed": true, "no_address": true,
	"bad_interface": true, "busy": true, "unsupported": true, "invalid_argument": true,
	"not_found": true, "owner_unavailable": true, "internal": true,
}

// Error is a contract error. BlockRestart tells netifd not to retry automatically
// (a condition only the user or SIM can change).
type Error struct {
	Code         string `json:"code"`
	Message      string `json:"message"`
	Retryable    bool   `json:"retryable"`
	BlockRestart bool   `json:"block_restart"`
}

func (e *Error) Error() string { return e.Code + ": " + e.Message }

// Errorf builds a contract error; unknown codes become internal.
func Errorf(code string, retryable, block bool, format string, a ...any) *Error {
	if !Codes[code] {
		code = "internal"
	}
	return &Error{Code: code, Message: fmt.Sprintf(format, a...), Retryable: retryable, BlockRestart: block}
}

// Backend is one connection-management implementation.
type Backend interface {
	Capabilities() Capabilities
	Ready() Readiness
	Up(Request) (Session, *Error)
	Status(id string) (Session, *Error)
	Down(id string) *Error
}

var ifnameRE = regexp.MustCompile(`^[A-Za-z0-9_.-]{1,15}$`)

// Validate checks a request against the contract before any backend sees it.
func (r Request) Validate(c Capabilities) *Error {
	if r.Schema != Version {
		return Errorf("invalid_argument", false, true, "request schema %d, want %d", r.Schema, Version)
	}
	switch r.Mode {
	case "", ModeRouted:
	case ModePassthrough:
		if !c.PassthroughIPv4 || r.IPFamily != "ipv4" || r.ContextID > 1 || r.ContextID < 0 {
			return Errorf("unsupported", false, true, "backend requires IPv4 passthrough on its primary context")
		}
	default:
		return Errorf("invalid_argument", false, true, "unknown session mode %q", r.Mode)
	}
	if r.IPFamily != "" && !contains(c.IPFamilies, r.IPFamily) {
		return Errorf("unsupported", false, true, "ip_family %q not supported by %s", r.IPFamily, c.Backend)
	}
	m := r.Auth.Method
	if m == "" {
		m = "none"
	}
	if !contains(c.AuthMethods, m) {
		return Errorf("unsupported", false, true, "auth method %q not supported by %s", m, c.Backend)
	}
	if r.APN == "" && !c.APNFromSIM {
		return Errorf("no_apn", false, true, "no APN and %s cannot provision one from the SIM", c.Backend)
	}
	return nil
}

// CheckSession enforces result invariants on every backend.
func CheckSession(s Session) *Error {
	if s.Mode != "" && s.Mode != ModeRouted && s.Mode != ModePassthrough {
		return Errorf("internal", false, true, "unknown session result mode")
	}
	if s.Mode == ModePassthrough && s.State == "connected" {
		if s.IPv4 == nil || s.Handoff == nil || s.MTU < 576 || s.MTU > 9000 {
			return Errorf("no_address", true, false, "incomplete IPv4 handoff")
		}
		address, addrErr := netip.ParseAddr(s.IPv4.Address)
		gateway, gatewayErr := netip.ParseAddr(s.Handoff.Gateway)
		h := s.Handoff
		if addrErr != nil || gatewayErr != nil || !address.Is4() || !gateway.Is4() ||
			!address.IsGlobalUnicast() || !gateway.IsGlobalUnicast() || address == gateway ||
			h.GatewayPrefixLength < 1 || h.GatewayPrefixLength > 32 ||
			h.DHCPPrefixLength < 1 || h.DHCPPrefixLength > 30 ||
			!netip.PrefixFrom(address, h.DHCPPrefixLength).Contains(gateway) {
			return Errorf("no_address", true, false, "invalid IPv4 handoff")
		}
	} else if s.Handoff != nil {
		return Errorf("internal", false, true, "handoff outside a connected passthrough session")
	}
	if s.State == "connected" {
		if !ifnameRE.MatchString(s.Interface) {
			return Errorf("bad_interface", true, false, "interface %q", s.Interface)
		}
		if s.IPv4 == nil && s.IPv6 == nil {
			return Errorf("no_address", true, false, "connected session without an address")
		}
		if s.IPv4 != nil && (s.IPv4.PrefixLength < 0 || s.IPv4.PrefixLength > 32) {
			return Errorf("no_address", true, false, "IPv4 prefix length %d", s.IPv4.PrefixLength)
		}
	}
	if s.ID == "" {
		return Errorf("internal", false, false, "session without id")
	}
	return nil
}

func contains(xs []string, x string) bool {
	for _, v := range xs {
		if v == x {
			return true
		}
	}
	return false
}
