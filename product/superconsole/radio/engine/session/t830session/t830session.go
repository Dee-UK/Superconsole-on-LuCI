// Package t830session is the MediaTek T830 backend of the cellular-session contract
// (docs/design/CELLULAR-SESSION-CONTRACT.md). It drives one platform-declared session
// helper through a fixed, narrow interface; everything else (runtime ownership, chroot or
// namespace, MIPC library, request generations, device nodes) belongs to the platform
// package that installs the helper and its declaration. The helper's reply shape is the
// heritage ER701 session JSON observed on hardware (qualification/kernel/evidence/
// er701-product1-t830-data-session-20261207.json). This package never names a library,
// port, AT or MIPC message.
//
// Helper interface (exit 0 and one JSON object on stdout; diagnostics on stderr):
//
//	<helper> radio               radio state
//	<helper> radio-on            turn the software radio on
//	<helper> connect             default-context connect; stdin: the APN line, or with
//	                             authentication the heritage profile-v2 lines
//	                             (APN, "profile-v2", pdp, roaming pdp, auth, username, password)
//	<helper> observe <cid>       read the session the modem reports for a context
//	<helper> disconnect <cid>    release a context
//
// Exit 1 may carry a complete failure-only schema-1 report from the owned worker.
// It never validates positive session facts. Other nonzero exits and signals invalidate
// all output; exit 2 means argument refusal and exit 124 is the worker deadline.
package t830session

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"net/netip"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"syscall"
	"time"

	"modemctl/session"
)

// Name is this backend's connection identifier in device profiles.
const Name = "t830session"

// DeclarationPath is installed by the T830 platform runtime package.
var DeclarationPath = "/usr/share/modem-runtime/t830-session.json"

// Declaration is the platform package's description of its session helper.
type Declaration struct {
	Schema          int    `json:"schema"`
	Runtime         string `json:"runtime"`
	Backend         string `json:"backend"`
	Helper          string `json:"helper"`
	ReadyFile       string `json:"ready_file"`
	CCCIBoot        string `json:"ccci_boot"`
	CCCIReady       string `json:"ccci_ready"`
	InterfacePrefix string `json:"interface_prefix"`
	// PassthroughIPv4 opts the device profile into IPv4 passthrough. The platform
	// package sets it only with the profile's own session, firewall and recovery
	// evidence (docs/design/PASSTHROUGH-EQUIVALENCE.md); absent means routed only.
	PassthroughIPv4 bool `json:"passthrough_ipv4,omitempty"`
}

// Backend implements session.Backend over the declared helper.
type Backend struct {
	Decl     Declaration
	DeclErr  error
	StateDir string
	Sleep    func(time.Duration)
	// Exec runs the helper with one operation; stdin may be empty.
	Exec func(timeout time.Duration, stdin string, args ...string) (string, error)
}

// New loads the declaration; a missing runtime is reported by Ready/Up, not here.
func New() *Backend {
	b := &Backend{StateDir: "/var/run/superconsole/session", Sleep: time.Sleep}
	raw, err := os.ReadFile(DeclarationPath)
	if err == nil {
		err = json.Unmarshal(raw, &b.Decl)
	}
	if err == nil {
		err = b.Decl.validate()
	}
	b.DeclErr = err
	b.Exec = b.run
	return b
}

var prefixRE = regexp.MustCompile(`^[a-z]{2,10}$`)

func (d Declaration) validate() error {
	switch {
	case d.Schema != 1 || d.Backend != Name:
		return fmt.Errorf("runtime declaration is not a %s schema-1 declaration", Name)
	case !filepath.IsAbs(d.Helper) || !filepath.IsAbs(d.ReadyFile) || !filepath.IsAbs(d.CCCIBoot):
		return errors.New("runtime declaration paths must be absolute")
	case d.CCCIReady == "" || !prefixRE.MatchString(d.InterfacePrefix):
		return errors.New("runtime declaration lacks a ready state or interface prefix")
	}
	return nil
}

// errRefused is a helper exit 2 (arguments refused).
var errRefused = errors.New("helper refused its arguments")

func (b *Backend) run(timeout time.Duration, stdin string, args ...string) (string, error) {
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	cmd := exec.CommandContext(ctx, b.Decl.Helper, args...)
	cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
	cmd.Cancel = func() error { return syscall.Kill(-cmd.Process.Pid, syscall.SIGKILL) }
	cmd.WaitDelay = 250 * time.Millisecond
	cmd.Env = []string{"PATH=/usr/bin:/bin:/usr/sbin:/sbin"}
	cmd.Stdin = strings.NewReader(stdin)
	var out, diag bytes.Buffer
	cmd.Stdout = &limited{w: &out, n: 64 << 10}
	cmd.Stderr = &limited{w: &diag, n: 4 << 10}
	err := cmd.Run()
	var exit *exec.ExitError
	if errors.As(err, &exit) && exit.ExitCode() == 2 {
		return "", errRefused
	}
	if err != nil {
		failure := session.ClassifyProcessFailure(err, ctx.Err())
		if failure.Kind == "exit" && failure.Exit == 1 {
			return out.String(), failure // failure diagnostics only; call validates them
		}
		return "", failure
	}
	return out.String(), nil
}

var wordRE = regexp.MustCompile(`^[a-z_]{1,40}$`)

type limited struct {
	w *bytes.Buffer
	n int
}

func (l *limited) Write(p []byte) (int, error) {
	if len(p) > l.n {
		return 0, errors.New("helper output too large")
	}
	l.n -= len(p)
	return l.w.Write(p)
}

// Capabilities: IPv4, an explicit APN, the modem's default context. Authentication uses
// the heritage profile-v2 input that the ER701 WAN script sent to the same helper.
// The helper reports MTU and live session state.
func (b *Backend) Capabilities() session.Capabilities {
	return session.Capabilities{Schema: session.Version, Backend: Name, Runtime: b.Decl.Runtime,
		IPFamilies: []string{"ipv4"}, AuthMethods: []string{"none", "pap", "chap", "pap-chap"}, APNFromSIM: false,
		MultipleContexts: false, LiveStatus: true, MTUReported: true, PassthroughIPv4: b.Decl.PassthroughIPv4}
}

func (b *Backend) readyErr() *session.Error {
	if b.DeclErr != nil {
		return session.Errorf("runtime_unavailable", false, true, "%v", b.DeclErr)
	}
	if st, err := os.Stat(b.Decl.Helper); err != nil || !st.Mode().IsRegular() || st.Mode()&0o111 == 0 {
		return session.Errorf("runtime_unavailable", false, true, "session helper %s not executable", b.Decl.Helper)
	}
	if _, err := os.Stat(b.Decl.ReadyFile); err != nil {
		return session.Errorf("runtime_not_ready", true, false, "runtime ready marker absent")
	}
	if boot, err := os.ReadFile(b.Decl.CCCIBoot); err != nil || !strings.Contains(string(boot), b.Decl.CCCIReady) {
		return session.Errorf("runtime_not_ready", true, false, "modem not ready")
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

// reply is the subset of the helper JSON this backend reads.
type reply struct {
	ActivationResult    *uint32       `json:"activation_result"`
	ActivationConfirmed bool          `json:"activation_confirmed"`
	CleanupAttempted    bool          `json:"cleanup_attempted"`
	CleanupConfirmed    bool          `json:"cleanup_confirmed"`
	Schema              int           `json:"schema"`
	Operation           string        `json:"operation"`
	State               string        `json:"state"`
	Error               *string       `json:"error"`
	Radio               *radioState   `json:"radio"`
	Session             *sessionFacts `json:"session"`
	Facts               *facts        `json:"facts"`
}

type sessionFacts struct {
	Facts *facts `json:"facts"`
}

type radioState struct {
	SoftwareOn bool `json:"software_on"`
	HardwareOn bool `json:"hardware_on"`
}

type facts struct {
	CID         *int     `json:"cid"`
	InterfaceID *int     `json:"interface_id"`
	IPv4        []string `json:"ipv4"`
	DNS4        []string `json:"dns4"`
	MTU4        *int     `json:"mtu4"`
	APN         string   `json:"apn"`
}

const (
	readTimeout    = 25 * time.Second
	connectTimeout = 60 * time.Second
)

func (b *Backend) call(timeout time.Duration, stdin string, args ...string) (reply, *session.Error) {
	var r reply
	out, err := b.Exec(timeout, stdin, args...)
	if errors.Is(err, errRefused) {
		return r, session.Errorf("internal", false, true, "session helper refused %s", args[0])
	}
	if err != nil {
		var failure *session.ProcessFailure
		if errors.As(err, &failure) {
			log.Printf("session_helper operation=%s failure=%s exit=%d signal=%d", args[0], failure.Kind, failure.Exit, failure.Signal)
			if failure.Kind == "exit" && failure.Exit == 1 {
				if json.Unmarshal([]byte(strings.TrimSpace(out)), &r) == nil && failureOnly(r, args[0]) {
					return reply{}, reportedFailure(r, args[0])
				}
			}
			if failure.Kind == "timeout" || (failure.Kind == "exit" && failure.Exit == 124) {
				return r, session.Errorf("runtime_unavailable", true, false, "Session helper timed out during %s.", args[0])
			}
			if failure.Kind == "unavailable" || (failure.Kind == "exit" && (failure.Exit == 126 || failure.Exit == 127)) {
				return r, session.Errorf("runtime_unavailable", false, true, "Session helper unavailable during %s.", args[0])
			}
			return r, session.Errorf("internal", false, true, "Session helper failed during %s (%s, exit=%d, signal=%d).", args[0], failure.Kind, failure.Exit, failure.Signal)
		}
		return r, session.Errorf("owner_unavailable", true, false, "Session helper unavailable during %s.", args[0])
	}
	if json.Unmarshal([]byte(strings.TrimSpace(out)), &r) != nil || r.Schema != 1 {
		return r, session.Errorf("internal", true, false, "session helper %s: invalid reply", args[0])
	}
	if r.State == "unavailable" || r.Error != nil {
		if !failureOnly(r, args[0]) {
			return reply{}, session.Errorf("internal", false, true, "Invalid session helper failure during %s.", args[0])
		}
		return reply{}, reportedFailure(r, args[0])
	}
	return r, nil
}

// A negative report is diagnostics, never a way to recover positive facts from an
// unsuccessful process. The observer has no operation field; session workers do.
func failureOnly(r reply, operation string) bool {
	return r.Schema == 1 && r.State == "unavailable" && r.Error != nil && wordRE.MatchString(*r.Error) &&
		r.Radio == nil && r.Session == nil && r.Facts == nil &&
		(r.Operation == "" || r.Operation == operation || (operation == "observe" && r.Operation == "query"))
}

func reportedFailure(r reply, operation string) *session.Error {
	if (r.ActivationConfirmed || r.CleanupAttempted || *r.Error == "activation_unconfirmed") && !r.CleanupConfirmed {
		return session.Errorf("internal", false, true, "Session activation failed with cleanup unconfirmed during %s.", operation)
	}
	switch *r.Error {
	case "modem_failure":
		if r.ActivationResult != nil && *r.ActivationResult != 0 {
			log.Printf("session_helper operation=%s reported_error=modem_failure modem_result=%d", operation, *r.ActivationResult)
			return session.Errorf("connect_failed", true, false, "Modem rejected %s (result=%d).", operation, *r.ActivationResult)
		}
		return session.Errorf("connect_failed", true, false, "Modem rejected %s.", operation)
	case "library_load", "library_api":
		return session.Errorf("runtime_unavailable", false, true, "Session runtime library unavailable during %s.", operation)
	case "transport_init", "reply_unavailable", "process_deadline", "activation_unconfirmed":
		return session.Errorf("runtime_unavailable", true, false, "Session runtime unavailable during %s.", operation)
	case "hardware_radio_off":
		return session.Errorf("radio_off", false, true, "Radio disabled in hardware.")
	case "radio_not_on":
		return session.Errorf("radio_off", true, false, "Radio did not turn on.")
	case "mobile_data_not_enabled":
		return session.Errorf("runtime_not_ready", true, false, "Modem data service is not ready.")
	case "invalid_apn", "invalid_credentials", "invalid_cid":
		return session.Errorf("invalid_argument", false, true, "Session helper refused the requested parameters.")
	case "unsupported_auth", "unsupported_pdp":
		return session.Errorf("unsupported", false, true, "Requested session parameters are unsupported.")
	case "request_allocation":
		return session.Errorf("internal", true, false, "Session helper could not allocate its request.")
	default:
		return session.Errorf("internal", false, true, "Session helper could not verify %s.", operation)
	}
}

var cidRE = regexp.MustCompile(`^t830:cid([0-7])$`)

func sessionID(cid int) string { return "t830:cid" + strconv.Itoa(cid) }

func parseID(id string) (int, *session.Error) {
	m := cidRE.FindStringSubmatch(id)
	if m == nil {
		return 0, session.Errorf("not_found", false, true, "unknown session %q", id)
	}
	n, _ := strconv.Atoi(m[1])
	return n, nil
}

// fromFacts converts the modem-reported facts into a contract session. The heritage
// handler and the 7 Dec hardware trial routed by device (no gateway): the CCMNI link is
// raw IP, so the reported gateway is not used for routing.
func (b *Backend) fromFacts(f *facts, status string) (session.Session, *session.Error) {
	if f == nil || f.CID == nil || *f.CID < 0 || *f.CID > 7 {
		return session.Session{}, session.Errorf("connect_failed", true, false, "no session reported")
	}
	s := session.Session{Schema: session.Version, ID: sessionID(*f.CID), State: "disconnected",
		DNS: []string{}, Mode: session.ModeRouted, StatusSource: status}
	if f.InterfaceID == nil || *f.InterfaceID < 0 || *f.InterfaceID > 31 || len(f.IPv4) == 0 {
		return s, nil
	}
	a, err := netip.ParseAddr(f.IPv4[0])
	if err != nil || !a.Is4() {
		return session.Session{}, session.Errorf("no_address", true, false, "invalid IPv4 address reported")
	}
	s.State = "connected"
	s.Interface = b.Decl.InterfacePrefix + strconv.Itoa(*f.InterfaceID)
	s.IPv4 = &session.IPv4{Address: a.String(), PrefixLength: 32}
	// Some networks report 0.0.0.0 as the first DNS server (observed on Vodafone UK by the
	// heritage WAN script, which dropped it); an unspecified address is not a server.
	for _, d := range f.DNS4 {
		if x, err := netip.ParseAddr(d); err == nil && x.Is4() && !x.IsUnspecified() {
			s.DNS = append(s.DNS, x.String())
		}
	}
	if f.MTU4 != nil && *f.MTU4 >= 576 && *f.MTU4 <= 9000 {
		s.MTU = *f.MTU4
	}
	s.APN = f.APN
	return s, nil
}

var wireAuth = map[string]string{"pap": "1", "chap": "2", "pap-chap": "3"}

func credential(v string) bool {
	return len(v) <= 125 && !strings.ContainsAny(v, "\x00\r\n") && strings.IndexFunc(v, func(r rune) bool { return r < 0x20 || r == 0x7f }) < 0
}

// connectInput is the helper's stdin: the APN line alone without authentication (the path
// qualified on 7 Dec 2026), otherwise the heritage profile-v2 lines with IPv4 for home and
// roaming and the wire auth code (1 PAP, 2 CHAP, 3 either).
func connectInput(r session.Request) (string, *session.Error) {
	m := r.Auth.Method
	if m == "" || m == "none" {
		if r.Auth.Username != "" || r.Auth.Password != "" {
			return "", session.Errorf("invalid_argument", false, true, "credentials given without an authentication method")
		}
		return r.APN + "\n", nil
	}
	code, ok := wireAuth[m]
	if !ok {
		return "", session.Errorf("unsupported", false, true, "auth method %q not supported", m)
	}
	if !credential(r.Auth.Username) || !credential(r.Auth.Password) {
		return "", session.Errorf("invalid_argument", false, true, "invalid credentials")
	}
	return strings.Join([]string{r.APN, "profile-v2", "1", "1", code, r.Auth.Username, r.Auth.Password}, "\n") + "\n", nil
}

var apnRE = regexp.MustCompile(`^[A-Za-z0-9][A-Za-z0-9.-]{0,99}$`)

// Up turns the software radio on when it is off, then connects the default context with
// the requested APN. Startup waiting and retry belong to netifd and the supervisor.
func (b *Backend) Up(r session.Request) (session.Session, *session.Error) {
	if e := b.readyErr(); e != nil {
		return session.Session{}, e
	}
	if r.ContextID != 0 {
		return session.Session{}, session.Errorf("unsupported", false, true, "only the default context is supported")
	}
	passthrough := r.Mode == session.ModePassthrough
	if passthrough && (!b.Decl.PassthroughIPv4 || r.IPFamily != "ipv4") {
		return session.Session{}, session.Errorf("unsupported", false, true, "IPv4 passthrough is not enabled for this runtime")
	}
	if !apnRE.MatchString(r.APN) {
		return session.Session{}, session.Errorf("invalid_argument", false, true, "invalid APN")
	}
	if _, e := connectInput(r); e != nil {
		return session.Session{}, e
	}
	radio, e := b.call(readTimeout, "", "radio")
	if e != nil {
		return session.Session{}, e
	}
	if radio.Radio == nil || !radio.Radio.SoftwareOn {
		if radio.Radio != nil && !radio.Radio.HardwareOn {
			return session.Session{}, session.Errorf("radio_off", false, true, "radio disabled in hardware")
		}
		on, e := b.call(readTimeout, "", "radio-on")
		if e != nil {
			return session.Session{}, e
		}
		if on.Radio == nil || !on.Radio.SoftwareOn {
			return session.Session{}, session.Errorf("radio_off", true, false, "radio did not turn on")
		}
		// Registration follows the radio; the 7 Dec trial connected 8 s after radio-on.
		b.Sleep(8 * time.Second)
	}
	input, e := connectInput(r)
	if e != nil {
		return session.Session{}, e
	}
	c, e := b.call(connectTimeout, input, "connect")
	if e != nil {
		return session.Session{}, e
	}
	var f *facts
	if c.Session != nil {
		f = c.Session.Facts
	}
	if c.State != "reported" || f == nil {
		return session.Session{}, session.Errorf("connect_failed", true, false, "connect not confirmed (%s)", helperError(c))
	}
	s, e := b.fromFacts(f, "live")
	if e != nil {
		return session.Session{}, e
	}
	if s.State != "connected" {
		_ = b.Down(s.ID)
		return session.Session{}, session.Errorf("no_address", true, false, "session without an IPv4 address")
	}
	if passthrough {
		if e := handOff(&s); e != nil {
			_ = b.Down(s.ID)
			return session.Session{}, e
		}
	}
	if e := session.CheckSession(s); e != nil {
		_ = b.Down(s.ID)
		return session.Session{}, e
	}
	_ = b.save(s)
	return s, nil
}

func helperError(r reply) string {
	if r.Error != nil && wordRE.MatchString(*r.Error) {
		return *r.Error
	}
	if wordRE.MatchString(r.State) {
		return r.State
	}
	return "unavailable"
}

// Status reads the session the modem reports for the context.
func (b *Backend) Status(id string) (session.Session, *session.Error) {
	cid, e := parseID(id)
	if e != nil {
		return session.Session{}, e
	}
	if e := b.readyErr(); e != nil {
		return session.Session{}, e
	}
	o, e := b.call(readTimeout, "", "observe", strconv.Itoa(cid))
	if e != nil {
		return session.Session{}, e
	}
	mode := b.recordedMode(id)
	if o.State != "reported" || o.Facts == nil {
		return session.Session{Schema: session.Version, ID: id, State: "disconnected", DNS: []string{},
			Mode: mode, StatusSource: "live"}, nil
	}
	s, e := b.fromFacts(o.Facts, "live")
	if e != nil {
		return session.Session{}, e
	}
	if s.ID != id {
		return session.Session{}, session.Errorf("internal", true, false, "modem reported another context")
	}
	if mode == session.ModePassthrough {
		if s.State != "connected" {
			s.Mode = mode
			return s, nil
		}
		if e := handOff(&s); e != nil {
			return session.Session{}, e
		}
	}
	return s, nil
}

// recordedMode is the mode Up recorded for this context. The modem reports facts only,
// so a passthrough session is known from the activation record; none means routed.
func (b *Backend) recordedMode(id string) string {
	raw, err := os.ReadFile(b.path(id))
	if err != nil {
		return session.ModeRouted
	}
	var s session.Session
	if json.Unmarshal(raw, &s) != nil || s.ID != id || s.Mode != session.ModePassthrough || !b.Decl.PassthroughIPv4 {
		return session.ModeRouted
	}
	return session.ModePassthrough
}

// handOff turns a connected routed session into the IPv4 handoff for one downstream
// client. The CCMNI link is raw IP: the carrier has no on-link gateway to borrow, so the
// LAN-side gateway is chosen in the address's /24 (.1, or .2 when the address is .1) and
// served as a /32 alias. That host in the carrier's /24 becomes unreachable from the
// client, as with any passthrough gateway alias. The contract requires a reported MTU.
func handOff(s *session.Session) *session.Error {
	a, err := netip.ParseAddr(s.IPv4.Address)
	if err != nil || !a.Is4() {
		return session.Errorf("no_address", true, false, "invalid IPv4 handoff address")
	}
	q := a.As4()
	if q[3] == 0 || q[3] == 255 {
		return session.Errorf("no_address", true, false, "carrier address cannot be handed to a /24 client")
	}
	if s.MTU < 576 || s.MTU > 9000 {
		return session.Errorf("no_address", true, false, "carrier MTU not reported")
	}
	g := q
	g[3] = 1
	if q[3] == 1 {
		g[3] = 2
	}
	s.Mode = session.ModePassthrough
	s.Handoff = &session.IPv4Handoff{Gateway: netip.AddrFrom4(g).String(), GatewayPrefixLength: 32, DHCPPrefixLength: 24}
	return nil
}

// Down releases the context. A modem that already dropped the context is not an error.
func (b *Backend) Down(id string) *session.Error {
	cid, e := parseID(id)
	if e != nil {
		return e
	}
	if e := b.readyErr(); e != nil && e.Code == "runtime_unavailable" {
		return e
	}
	d, e := b.call(readTimeout, "", "disconnect", strconv.Itoa(cid))
	if e != nil {
		return e
	}
	if d.State != "reported" && d.State != "disconnected" {
		return session.Errorf("internal", true, false, "disconnect not confirmed (%s)", helperError(d))
	}
	_ = os.Remove(b.path(id))
	return nil
}

func (b *Backend) path(id string) string {
	return filepath.Join(b.StateDir, strings.ReplaceAll(id, ":", "_")+".json")
}

func (b *Backend) save(s session.Session) error {
	if err := os.MkdirAll(b.StateDir, 0o700); err != nil {
		return err
	}
	raw, _ := json.Marshal(s)
	tmp := b.path(s.ID) + ".tmp"
	if err := os.WriteFile(tmp, raw, 0o600); err != nil {
		return err
	}
	return os.Rename(tmp, b.path(s.ID))
}
