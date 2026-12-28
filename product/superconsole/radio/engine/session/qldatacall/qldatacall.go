// Package qldatacall is the Quectel QL data-call backend of the cellular-session contract.
// It is the first backend, translated from the accepted E5 RG500L netifd handler
// (heritage device/e5-radio/files/lib/netifd/proto/e5cell.sh, IMP-0008): same ordering,
// waits, defaults and retries. Everything Quectel-specific (client options, output
// shapes, numeric codes, call ids) stays inside this package. The runtime package
// declares where its client and readiness markers are (/usr/share/modem-runtime/runtime.json).
package qldatacall

import (
	"context"
	"crypto/rand"
	"encoding/json"
	"fmt"
	"net"
	"net/netip"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"time"

	"modemctl/session"
)

// Name is this backend's connection identifier in device profiles.
const Name = "qldatacall"

// DeclarationPath is installed by a Quectel modem-runtime package.
var DeclarationPath = "/usr/share/modem-runtime/runtime.json"

// Declaration is the runtime package's description of its QL client.
type Declaration struct {
	Schema          int             `json:"schema"`
	Runtime         string          `json:"runtime"`
	Backend         string          `json:"backend"`
	Client          string          `json:"client"`
	RadioClient     string          `json:"radio_client,omitempty"`
	ReadyFile       string          `json:"ready_file"`
	ThermalStopFile string          `json:"thermal_stop_file"`
	CCCIBoot        string          `json:"ccci_boot"`
	CCCIReady       string          `json:"ccci_ready"`
	CCCIStateModel  string          `json:"ccci_state_model,omitempty"`
	PassthroughIPv4 bool            `json:"passthrough_ipv4,omitempty"`
	Lifecycle       *RuntimeControl `json:"lifecycle,omitempty"`
}

// Backend implements session.Backend over a QL client.
type Backend struct {
	ProcRoot    string // /proc in production; injectable process facts in offline qualification
	ControlExec func(context.Context, string, ...string) error
	Decl        Declaration
	DeclErr     error
	StateDir    string
	Sleep       func(time.Duration)
	Exec        func(name string, args ...string) (string, error)
}

// New loads the runtime declaration; a missing runtime is reported by Ready/Up, not here.
func New() *Backend {
	b := &Backend{StateDir: "/var/run/superconsole/session", Sleep: time.Sleep, Exec: run}
	raw, err := os.ReadFile(DeclarationPath)
	if err == nil {
		err = json.Unmarshal(raw, &b.Decl)
	}
	if err == nil && (b.Decl.Schema != 1 || b.Decl.Backend != Name || b.Decl.Client == "") {
		err = fmt.Errorf("runtime declaration is not a %s schema-1 declaration", Name)
	}
	b.DeclErr = err
	return b
}

func run(name string, args ...string) (string, error) {
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, name, args...)
	cmd.Env = []string{"PATH=/usr/bin:/bin:/usr/sbin:/sbin"} // as the accepted handler: no LD_LIBRARY_PATH
	out, err := cmd.Output()
	if err != nil {
		return strings.TrimSpace(string(out)), processFailure(err, ctx.Err())
	}
	return strings.TrimSpace(string(out)), err
}

// Capabilities: the accepted handler configured IPv4 only and reported no IPv6 or MTU.
func (b *Backend) Capabilities() session.Capabilities {
	return session.Capabilities{Schema: session.Version, Backend: Name, Runtime: b.Decl.Runtime,
		IPFamilies: []string{"ipv4", "ipv4v6"}, AuthMethods: []string{"none", "pap", "chap", "pap-chap"},
		APNFromSIM: true, MultipleContexts: false, LiveStatus: false, MTUReported: false, PassthroughIPv4: b.Decl.PassthroughIPv4}
}

func (b *Backend) readyErr() *session.Error {
	if b.DeclErr != nil {
		return session.Errorf("runtime_unavailable", false, true, "%v", b.DeclErr)
	}
	if st, err := os.Stat(b.Decl.Client); err != nil || st.Mode()&0o111 == 0 {
		return session.Errorf("runtime_unavailable", false, true, "client %s not executable", b.Decl.Client)
	}
	if b.Decl.ThermalStopFile != "" {
		if _, err := os.Stat(b.Decl.ThermalStopFile); err == nil {
			return session.Errorf("thermal_stop", false, true, "modem runtime stopped by its thermal guard")
		}
	}
	if phase, known := b.runtimePhase(); known && phase.Runtime == "disabled" {
		return session.Errorf("radio_off", false, true, "modem runtime is administratively stopped")
	}
	if b.hasCCCIStateModel() {
		if state, known := b.ccciState(); known && state == 5 {
			return session.Errorf("runtime_not_ready", true, false, "modem is in a native exception state")
		}
	}
	if _, err := os.Stat(b.Decl.ReadyFile); err != nil {
		return session.Errorf("runtime_not_ready", true, false, "runtime ready marker absent")
	}
	if boot, err := os.ReadFile(b.Decl.CCCIBoot); err != nil || !strings.Contains(string(boot), b.Decl.CCCIReady) {
		return session.Errorf("runtime_not_ready", true, false, "modem not READY")
	}
	return nil
}

// Ready reports discovery and readiness without changing modem state.
func (b *Backend) Ready() session.Readiness {
	if e := b.readyErr(); e != nil {
		return session.Readiness{Schema: session.Version, Ready: false, Reason: e.Code}
	}
	return session.Readiness{Schema: session.Version, Ready: true}
}

// braces returns the {...} object the client prints, as the accepted handler extracted it.
func braces(s string) string {
	i, j := strings.Index(s, "{"), strings.LastIndex(s, "}")
	if i < 0 || j < i {
		return ""
	}
	return s[i : j+1]
}

// QL numeric conventions used by the accepted handler. Only the defaults (auth 1, ip
// type 3) are qualified; the other mappings follow the same QL convention, unverified on
// hardware (CELLULAR-SESSION-CONTRACT.md).
var authCode = map[string]int{"none": 0, "pap": 1, "chap": 2, "pap-chap": 3}
var ipCode = map[string]int{"ipv4": 1, "ipv6": 2, "ipv4v6": 3}

type provision struct {
	APN       string `json:"apn"`
	AuthType  any    `json:"auth_type"`
	User      string `json:"user"`
	Password  string `json:"password"`
	Protocol  any    `json:"protocol"`
	Roaming   any    `json:"roaming_protocol"`
	IAAPN     string `json:"iaapn"`
	IAProtocl any    `json:"iaprotocol"`
}

func num(v any, def int) int {
	switch x := v.(type) {
	case float64:
		return int(x)
	case string:
		if n, err := strconv.Atoi(x); err == nil {
			return n
		}
	}
	return def
}

var ccmni = regexp.MustCompile(`^ccmni[0-9]{1,2}$`)

func maskLen(m string) int {
	if n, err := strconv.Atoi(m); err == nil && n >= 0 && n <= 32 {
		return n // the modem reports v4_mask as a prefix length
	}
	n := 0
	for _, o := range strings.Split(m, ".") {
		switch o {
		case "255":
			n += 8
		case "254":
			n += 7
		case "252":
			n += 6
		case "248":
			n += 5
		case "240":
			n += 4
		case "224":
			n += 3
		case "192":
			n += 2
		case "128":
			n++
		case "0":
		default:
			return 32
		}
	}
	return n
}

// handoff translates the retained mode-3 IPv4 addressing calculations. Do
// not substitute routed gateway defaults for omitted provider information.
func handoff(res map[string]any, address string) (*session.IPv4Handoff, int, bool) {
	parseInt := func(name string, low, high int) (int, bool) {
		value, err := strconv.Atoi(fmt.Sprint(res[name]))
		return value, err == nil && value >= low && value <= high
	}
	offset, offsetOK := parseInt("odu_dhcp_offset", 0, 65535)
	mtu, mtuOK := parseInt("mtu", 576, 9000)
	ip, err := netip.ParseAddr(address)
	alias, aliasErr := netip.ParseAddr(fmt.Sprint(res["odu_addr"]))
	if !offsetOK || !mtuOK || err != nil || aliasErr != nil || !ip.Is4() || !alias.Is4() {
		return nil, 0, false
	}
	mask := fmt.Sprint(res["v4_mask"])
	prefix, maskErr := strconv.Atoi(mask)
	if maskErr != nil {
		raw := net.ParseIP(mask).To4()
		if raw == nil {
			return nil, 0, false
		}
		prefix, _ = net.IPMask(raw).Size()
	}
	if prefix < 1 || prefix > 32 {
		return nil, 0, false
	}
	gateway := alias.As4()
	carrier := ip.As4()
	switch offset {
	case 0:
		gateway = carrier
		gateway[3] = 2
		prefix = 8
	case 255:
		prefix = 16
	case 253:
		gateway = carrier
		gateway[3] = 251
	case 2:
		gateway = carrier
		gateway[3] = 4
	}
	if carrier[3] == 0 || carrier[3] == 255 || gateway[3] == 0 || gateway[3] == 255 {
		return nil, 0, false
	}
	return &session.IPv4Handoff{Gateway: netip.AddrFrom4(gateway).String(),
		GatewayPrefixLength: prefix, DHCPPrefixLength: 24}, mtu, true
}

// Up waits for runtime, radio and SIM availability before requesting any SIM-derived APN.
// An explicit APN can use a SIM at the vendor READY stage.
func (b *Backend) Up(r session.Request) (session.Session, *session.Error) {
	if b.DeclErr != nil {
		return session.Session{}, b.readyErr()
	}
	callid := r.ContextID
	if callid < 0 || callid > 255 {
		return session.Session{}, session.Errorf("invalid_argument", false, true, "invalid context %d", callid)
	}
	if callid == 0 {
		callid = 1
	}
	if r.Mode == session.ModePassthrough &&
		(!b.Decl.PassthroughIPv4 || r.IPFamily != "ipv4" || callid != 1) {
		return session.Session{}, session.Errorf("unsupported", false, true, "IPv4 handoff unavailable for this runtime or context")
	}
	apn, iaapn, user, pass := r.APN, r.AttachAPN, r.Auth.Username, r.Auth.Password
	method := r.Auth.Method
	if method == "" {
		method = "none"
	}
	auth, iptype, roaming, iaip := 1, 3, 3, -1
	if r.Auth.Method != "" {
		auth = authCode[method]
	}
	if r.IPFamily != "" {
		iptype = ipCode[r.IPFamily]
	}
	// Startup/fault recovery belongs to the owner supervisor and netifd retry
	// policy. Do not hold the mutation executor for minutes waiting on a dead
	// runtime: that would starve the very recovery operation it needs.
	if e := b.readyErr(); e != nil {
		return session.Session{}, e
	}
	radio, failure := b.execute(b.Decl.Client, "--nw_radio_state_get")
	if failure != nil {
		return session.Session{}, failure
	}
	if _, err := strconv.ParseUint(radio, 10, 32); err != nil {
		return session.Session{}, invalidReply("--nw_radio_state_get")
	}
	if radio != "2" {
		// The existing T750 activation helper requests on once and reads it back.
		// Startup waiting/backoff belongs to netifd, not the mutation executor.
		if b.Decl.RadioClient != "" {
			if _, err := b.execute(b.Decl.RadioClient, "--nw_radio_state_set", "1"); err != nil {
				return session.Session{}, err
			}
		}
		radio, failure = b.execute(b.Decl.Client, "--nw_radio_state_get")
		if failure != nil {
			return session.Session{}, failure
		}
		if _, err := strconv.ParseUint(radio, 10, 32); err != nil {
			return session.Session{}, invalidReply("--nw_radio_state_get")
		}
		if radio != "2" {
			return session.Session{}, session.Errorf("radio_off", true, false, "radio not on")
		}
	}
	status, failure := b.execute(b.Decl.Client, "--show_sim_status")
	if failure != nil {
		return session.Session{}, failure
	}
	if status != "QL_SIM_STATUS_COMPLETE_READY" && !(status == "QL_SIM_STATUS_READY" && apn != "") {
		switch status {
		case "QL_SIM_STATUS_SIM_PIN":
			return session.Session{}, session.Errorf("sim_pin_locked", false, true, "SIM PIN required")
		case "QL_SIM_STATUS_SIM_PUK":
			return session.Session{}, session.Errorf("sim_puk_locked", false, true, "SIM PUK required")
		case "QL_SIM_STATUS_NOT_INSERT", "QL_SIM_STATUS_BUSY", "QL_SIM_STATUS_READY":
			return session.Session{}, session.Errorf("sim_not_ready", true, false, "SIM absent, initializing or not ready")
		}
		return session.Session{}, invalidReply("--show_sim_status")
	}
	fromSIM := false
	if apn == "" {
		out, err := b.execute(b.Decl.Client, "--apn_provision_by_sim")
		if err != nil {
			return session.Session{}, err
		}
		var fields map[string]json.RawMessage
		if json.Unmarshal([]byte(braces(out)), &fields) != nil || fields["apn"] == nil {
			return session.Session{}, invalidReply("--apn_provision_by_sim")
		}
		var apnValue any
		if json.Unmarshal(fields["apn"], &apnValue) != nil {
			return session.Session{}, invalidReply("--apn_provision_by_sim")
		}
		if _, ok := apnValue.(string); !ok {
			return session.Session{}, invalidReply("--apn_provision_by_sim")
		}
		var p provision
		if json.Unmarshal([]byte(braces(out)), &p) != nil {
			return session.Session{}, invalidReply("--apn_provision_by_sim")
		}
		if p.APN != "" {
			apn, user, pass, iaapn = p.APN, p.User, p.Password, p.IAAPN
			auth, iptype, roaming, iaip = num(p.AuthType, auth), num(p.Protocol, iptype), num(p.Roaming, roaming), num(p.IAProtocl, -1)
			if r.IPFamily != "" {
				iptype = ipCode[r.IPFamily] // a chosen family wins over the SIM's profile
			}
			fromSIM = true
		}
		if apn == "" {
			return session.Session{}, session.Errorf("no_apn", false, true, "no APN configured or provisioned from the SIM")
		}
	}
	if iaapn == "" {
		iaapn = apn
	}
	if iaip < 0 {
		iaip = iptype
	}
	mode := 1
	if r.Mode == session.ModePassthrough {
		mode = 3
		iptype = 1
	}
	id := strconv.Itoa(callid)
	sessionID := "ql:" + id
	var generation [16]byte
	if _, err := rand.Read(generation[:]); err != nil {
		return session.Session{}, session.Errorf("internal", true, false, "allocate activation identity: %v", err)
	}
	sessionID += fmt.Sprintf(".%x", generation)
	if callid == 1 {
		if _, err := b.execute(b.Decl.Client, "--check_ia", iaapn, strconv.Itoa(iaip), strconv.Itoa(roaming), user, pass, strconv.Itoa(auth), "0xfffdffff"); err != nil {
			return session.Session{}, err
		}
	}
	if _, err := b.execute(b.Decl.Client, "--check_nw_status"); err != nil {
		return session.Session{}, err
	}
	if err := b.deactivate(id); err != nil {
		return session.Session{}, err
	}
	if err := os.Remove(b.path(sessionID)); err != nil && !os.IsNotExist(err) {
		return session.Session{}, session.Errorf("internal", true, false, "retire prior activation identity: %v", err)
	}
	var res map[string]any
	activate := func() *session.Error {
		args, _ := json.Marshal(map[string]any{"call_id": callid, "apn": apn, "ip_type": iptype, "roaming_type": roaming,
			"auth_type": auth, "username": user, "password": pass, "bearer_bitmask": "0xfffdffff", "mtu": 0, "mode": mode})
		for retry := 5; ; {
			res = nil
			out, err := b.execute(b.Decl.Client, "--data_call_act", string(args))
			if err != nil {
				return err
			}
			if json.Unmarshal([]byte(braces(out)), &res) != nil || res == nil {
				return invalidReply("--data_call_act")
			}
			code := fmt.Sprint(res["result"])
			if _, err := strconv.Atoi(code); err != nil {
				return invalidReply("--data_call_act")
			}
			if code == "0" {
				return nil
			}
			if retry--; retry <= 0 {
				return session.Errorf("connect_failed", true, false, "data call activation failed (result %s)", code)
			}
			if code == "-1013" {
				if err := b.deactivate(id); err != nil {
					return err
				}
			}
			b.Sleep(3 * time.Second)
		}
	}
	if err := activate(); err != nil {
		return session.Session{}, err
	}
	str := func(k string) string { s, _ := res[k].(string); return s }
	// A network may answer a dual-stack request with IPv6 alone. This session needs IPv4,
	// so ask once for that family before reporting no address.
	if iptype == ipCode["ipv4v6"] && str("v4_addr") == "" {
		if err := b.deactivate(id); err != nil {
			return session.Session{}, err
		}
		iptype = ipCode["ipv4"]
		if err := activate(); err != nil {
			return session.Session{}, err
		}
	}
	ifname := str("ifname")
	if !ccmni.MatchString(ifname) {
		if mode == 3 {
			_ = b.deactivate(id)
		}
		return session.Session{}, session.Errorf("bad_interface", true, false, "interface %q", ifname)
	}
	if str("v4_addr") == "" {
		if mode == 3 {
			_ = b.deactivate(id)
		}
		return session.Session{}, session.Errorf("no_address", true, false, "no IPv4 address")
	}
	// RG600L reports v4_mask as a JSON number, RG500L as a string.
	mask := "255.255.255.255"
	if v, ok := res["v4_mask"]; ok && v != nil && fmt.Sprint(v) != "" {
		mask = fmt.Sprint(v)
	}
	s := session.Session{ID: sessionID, State: "connected", Interface: ifname,
		IPv4: &session.IPv4{Address: str("v4_addr"), PrefixLength: maskLen(mask), Gateway: str("v4_gw")},
		DNS:  []string{}, APN: apn, APNFromSIM: fromSIM, StatusSource: "cached"}
	for _, k := range []string{"v4_dns1", "v4_dns2"} {
		if v := str(k); v != "" {
			s.DNS = append(s.DNS, v)
		}
	}
	if mode == 3 {
		handoff, mtu, valid := handoff(res, s.IPv4.Address)
		// The r43 planner computed these aliases, but the live runtime
		// refused them pending hardware qualification.
		offset, _ := strconv.Atoi(fmt.Sprint(res["odu_dhcp_offset"]))
		switch offset {
		case 0, 2, 253, 255:
			valid = false
		}
		s.Mode = session.ModePassthrough
		s.Handoff = handoff
		s.MTU = mtu
		if !valid || session.CheckSession(s) != nil {
			_ = b.deactivate(id)
			return session.Session{}, session.Errorf("no_address", true, false, "incomplete or invalid provider IPv4 handoff")
		}
		s.IPv4.Gateway = "" // the leased downstream gateway is distinct from routed WAN.
	}
	if err := b.save(s); err != nil {
		_ = b.deactivate(id)
		return session.Session{}, session.Errorf("internal", true, false, "persist activation identity: %v", err)
	}
	return s, nil
}

var sessionIDRE = regexp.MustCompile(`^ql:([0-9]+)(\.[0-9a-f]{32})?$`)

func (b *Backend) path(id string) string {
	match := sessionIDRE.FindStringSubmatch(id)
	return filepath.Join(b.StateDir, "ql_"+match[1]+".json")
}

func (b *Backend) save(s session.Session) error {
	if err := os.MkdirAll(b.StateDir, 0o700); err != nil {
		return err
	}
	raw, err := json.Marshal(s)
	if err != nil {
		return err
	}
	path := b.path(s.ID)
	if err = os.WriteFile(path+".tmp", raw, 0o600); err != nil {
		return err
	}
	return os.Rename(path+".tmp", path)
}

func (b *Backend) recorded(id string) (session.Session, *session.Error) {
	if !sessionIDRE.MatchString(id) {
		return session.Session{}, session.Errorf("invalid_argument", false, false, "session id %q", id)
	}
	raw, err := os.ReadFile(b.path(id))
	if os.IsNotExist(err) {
		return session.Session{}, session.Errorf("not_found", false, false, "no session %s", id)
	}
	if err != nil {
		return session.Session{}, session.Errorf("internal", true, false, "read activation identity: %v", err)
	}
	var s session.Session
	if json.Unmarshal(raw, &s) != nil {
		return session.Session{}, session.Errorf("internal", false, false, "session record %s unreadable", id)
	}
	if s.ID != id {
		return session.Session{}, session.Errorf("not_found", false, false, "activation %s has been superseded", id)
	}
	return s, nil
}

// Status returns the session recorded by Up (the QL client offers no status query this
// backend has qualified), with the interface's presence checked live.
func (b *Backend) Status(id string) (session.Session, *session.Error) {
	s, e := b.recorded(id)
	if e != nil {
		return session.Session{}, e
	}
	if e := b.sessionHealth(); e != nil {
		return session.Session{}, e
	}
	if _, err := os.Stat("/sys/class/net/" + s.Interface); err != nil {
		s.State = "disconnected"
		s.Handoff = nil
	}
	return s, nil
}

// Down deactivates the call, as the accepted teardown.
var deactivationCode = regexp.MustCompile(`(?i)\b(?:result|ret|return_code|error_code)\s*[:=]\s*(-?[0-9]+)\b`)

// The retained client has no qualified live status query. Preserve its accepted
// silent-success form, but never discard known transport or negative replies.
func (b *Backend) deactivate(id string) *session.Error {
	out, err := b.execute(b.Decl.Client, "--data_call_deact", id)
	if err != nil {
		return err
	}
	failed := false
	if object := braces(out); object != "" {
		var reply map[string]any
		if json.Unmarshal([]byte(object), &reply) == nil {
			if value, present := reply["result"]; present {
				code, parseErr := strconv.Atoi(fmt.Sprint(value))
				failed = failed || parseErr != nil || code != 0
			}
		}
	}
	for _, match := range deactivationCode.FindAllStringSubmatch(out, -1) {
		code, parseErr := strconv.Atoi(match[1])
		failed = failed || parseErr != nil || code != 0
	}
	text := strings.TrimSpace(out)
	if code, parseErr := strconv.Atoi(text); parseErr == nil && code != 0 {
		failed = true
	}
	switch strings.ToLower(text) {
	case "error", "fail", "failed", "failure":
		failed = true
	}
	if failed {
		return session.Errorf("connect_failed", true, false, "data call deactivation was refused")
	}
	return nil
}

func (b *Backend) Down(id string) *session.Error {
	match := sessionIDRE.FindStringSubmatch(id)
	if match == nil {
		return session.Errorf("invalid_argument", false, false, "session id %q", id)
	}
	if b.DeclErr != nil {
		return b.readyErr()
	}
	{
		if _, e := b.recorded(id); e != nil {
			if e.Code == "not_found" {
				return nil
			}
			return e
		}
	}
	if err := b.deactivate(match[1]); err != nil {
		return err
	}
	if err := os.Remove(b.path(id)); err != nil && !os.IsNotExist(err) {
		return session.Errorf("internal", true, false, "cannot remove the deactivated session record")
	}
	return nil
}
