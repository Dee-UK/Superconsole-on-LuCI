package t830session

import (
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"modemctl/session"
)

// Replies follow the heritage helper JSON observed on hardware on 7 Dec 2026; addresses
// are documentation addresses.
const (
	radioOff  = `{"schema":1,"operation":"radio","state":"reported","error":null,"radio":{"software_on":false,"hardware_on":true},"session":null}`
	radioOn   = `{"schema":1,"operation":"radio-on","state":"reported","error":null,"radio":{"software_on":true,"hardware_on":true},"session":null}`
	radioOnRd = `{"schema":1,"operation":"radio","state":"reported","error":null,"radio":{"software_on":true,"hardware_on":true},"session":null}`
	connected = `{"schema":1,"operation":"connect","state":"reported","error":null,"radio":{"software_on":true,"hardware_on":true},"session":{"facts":{"cid":1,"interface_id":1,"pdp_type":1,"apn":"internet.example","ipv4":["192.0.2.10"],"ipv6":[],"dns4":["198.51.100.1","198.51.100.2"],"gateway4":"192.0.2.1","mtu4":1380}}}`
	observed  = `{"schema":1,"sequence":1,"requested_cid":1,"state":"reported","error":null,"facts":{"cid":1,"interface_id":1,"pdp_type":1,"apn":"internet.example","ipv4":["192.0.2.10"],"dns4":["198.51.100.1"],"mtu4":1380}}`
	refused   = `{"schema":1,"operation":"connect","state":"unavailable","error":"modem_failure","radio":null,"session":null}`
	discOK    = `{"schema":1,"operation":"disconnect","state":"reported","error":null,"session":null}`
)

type step struct {
	args, stdin, out string
	err              error
}

type fake struct {
	t     *testing.T
	steps []step
	slept time.Duration
}

func (f *fake) exec(_ time.Duration, stdin string, args ...string) (string, error) {
	f.t.Helper()
	if len(f.steps) == 0 {
		f.t.Fatalf("unexpected helper call %v", args)
	}
	s := f.steps[0]
	f.steps = f.steps[1:]
	if got := strings.Join(args, " "); got != s.args {
		f.t.Fatalf("helper call %q, want %q", got, s.args)
	}
	if stdin != s.stdin {
		f.t.Fatalf("helper stdin %q, want %q", stdin, s.stdin)
	}
	return s.out, s.err
}

func backend(t *testing.T, steps ...step) (*Backend, *fake) {
	t.Helper()
	dir := t.TempDir()
	helper := filepath.Join(dir, "session")
	ready := filepath.Join(dir, "ready")
	boot := filepath.Join(dir, "boot")
	for p, data := range map[string]string{helper: "#!/bin/sh\n", ready: "", boot: "md1:4 | md2:n/a\n"} {
		if err := os.WriteFile(p, []byte(data), 0o700); err != nil {
			t.Fatal(err)
		}
	}
	f := &fake{t: t, steps: steps}
	b := &Backend{StateDir: filepath.Join(dir, "state"), Exec: f.exec,
		Decl: Declaration{Schema: 1, Runtime: "modem-runtime-t830", Backend: Name, Helper: helper,
			ReadyFile: ready, CCCIBoot: boot, CCCIReady: "md1:4", InterfacePrefix: "ccmni"}}
	b.Sleep = func(d time.Duration) { f.slept += d }
	return b, f
}

func req(apn string) session.Request {
	return session.Request{Schema: 1, APN: apn, Auth: session.Auth{Method: "none"}}
}

func TestUpTurnsRadioOnThenConnects(t *testing.T) {
	b, f := backend(t, step{"radio", "", radioOff, nil}, step{"radio-on", "", radioOn, nil},
		step{"connect", "internet.example\n", connected, nil})
	s, e := b.Up(req("internet.example"))
	if e != nil {
		t.Fatal(e)
	}
	if s.ID != "t830:cid1" || s.State != "connected" || s.Interface != "ccmni1" || s.IPv4 == nil ||
		s.IPv4.Address != "192.0.2.10" || s.IPv4.PrefixLength != 32 || s.IPv4.Gateway != "" ||
		s.MTU != 1380 || len(s.DNS) != 2 || s.StatusSource != "live" {
		t.Fatalf("session %+v", s)
	}
	if f.slept != 8*time.Second || len(f.steps) != 0 {
		t.Fatalf("slept %v, steps left %d", f.slept, len(f.steps))
	}
	if _, err := os.Stat(b.path(s.ID)); err != nil {
		t.Fatalf("session not recorded: %v", err)
	}
}

func TestUpSkipsRadioOnWhenAlreadyOn(t *testing.T) {
	b, f := backend(t, step{"radio", "", radioOnRd, nil}, step{"connect", "internet.example\n", connected, nil})
	if _, e := b.Up(req("internet.example")); e != nil {
		t.Fatal(e)
	}
	if f.slept != 0 {
		t.Fatalf("slept %v", f.slept)
	}
}

func TestUpFailuresAreContractErrors(t *testing.T) {
	for _, tc := range []struct {
		name  string
		steps []step
		code  string
		retry bool
	}{
		{"connect-unconfirmed", []step{{"radio", "", radioOnRd, nil}, {"connect", "internet.example\n", refused, nil}}, "connect_failed", true},
		{"helper-refused", []step{{"radio", "", "", errRefused}}, "internal", false},
		{"helper-failed", []step{{"radio", "", "", errors.New("exit status 1")}}, "owner_unavailable", true},
		{"invalid-json", []step{{"radio", "", "not json", nil}}, "internal", true},
		{"radio-stays-off", []step{{"radio", "", radioOff, nil}, {"radio-on", "", radioOff, nil}}, "radio_off", true},
		{"no-address", []step{{"radio", "", radioOnRd, nil},
			{"connect", "internet.example\n", strings.Replace(connected, `"ipv4":["192.0.2.10"]`, `"ipv4":[]`, 1), nil},
			{"disconnect 1", "", discOK, nil}}, "no_address", true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			b, f := backend(t, tc.steps...)
			_, e := b.Up(req("internet.example"))
			if e == nil || e.Code != tc.code || e.Retryable != tc.retry {
				t.Fatalf("got %+v, want %s retryable=%v", e, tc.code, tc.retry)
			}
			if len(f.steps) != 0 {
				t.Fatalf("%d helper calls not made", len(f.steps))
			}
		})
	}
}

func TestUpRefusesBeforeTouchingTheModem(t *testing.T) {
	b, _ := backend(t)
	for _, r := range []session.Request{req(""), req("bad apn"), req("-x"), {Schema: 1, APN: "ok", ContextID: 2}} {
		if _, e := b.Up(r); e == nil {
			t.Fatalf("request %+v accepted", r)
		}
	}
	if err := os.Remove(b.Decl.ReadyFile); err != nil {
		t.Fatal(err)
	}
	if _, e := b.Up(req("internet.example")); e == nil || e.Code != "runtime_not_ready" || !e.Retryable {
		t.Fatalf("not-ready: %+v", e)
	}
	if b.Ready().Ready {
		t.Fatal("ready without marker")
	}
	b2, _ := backend(t)
	if err := os.WriteFile(b2.Decl.CCCIBoot, []byte("md1:0\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	if _, e := b2.Up(req("internet.example")); e == nil || e.Code != "runtime_not_ready" {
		t.Fatalf("modem not booted: %+v", e)
	}
	b3, _ := backend(t)
	b3.DeclErr = errors.New("absent")
	if _, e := b3.Up(req("internet.example")); e == nil || e.Code != "runtime_unavailable" || !e.BlockRestart {
		t.Fatalf("no runtime: %+v", e)
	}
}

func TestStatusAndDown(t *testing.T) {
	b, f := backend(t, step{"observe 1", "", observed, nil})
	s, e := b.Status("t830:cid1")
	if e != nil || s.State != "connected" || s.Interface != "ccmni1" || len(s.DNS) != 1 {
		t.Fatalf("status %+v %v", s, e)
	}
	f.steps = []step{{"observe 1", "", strings.Replace(observed, `"state":"reported"`, `"state":"unavailable"`, 1), nil}}
	if _, e := b.Status("t830:cid1"); e == nil || e.Code != "internal" {
		t.Fatalf("unavailable reply with positive facts accepted: %+v", e)
	}
	f.steps = []step{{"observe 1", "", strings.Replace(observed, `"ipv4":["192.0.2.10"]`, `"ipv4":[]`, 1), nil}}
	if s, e := b.Status("t830:cid1"); e != nil || s.State != "disconnected" {
		t.Fatalf("dropped session %+v %v", s, e)
	}
	f.steps = []step{{"observe 1", "", strings.Replace(observed, `"cid":1`, `"cid":2`, 1), nil}}
	if _, e := b.Status("t830:cid1"); e == nil {
		t.Fatal("another context accepted")
	}
	if _, e := b.Status("ql:1"); e == nil || e.Code != "not_found" {
		t.Fatalf("foreign id: %v", e)
	}
	f.steps = []step{{"disconnect 1", "", discOK, nil}}
	if e := b.Down("t830:cid1"); e != nil {
		t.Fatal(e)
	}
	f.steps = []step{{"disconnect 1", "", refused, nil}}
	if e := b.Down("t830:cid1"); e == nil {
		t.Fatal("unconfirmed disconnect accepted")
	}
	if len(f.steps) != 0 {
		t.Fatal("helper call not made")
	}
}

func TestDeclarationValidation(t *testing.T) {
	good := Declaration{Schema: 1, Backend: Name, Helper: "/usr/libexec/x", ReadyFile: "/var/run/r",
		CCCIBoot: "/sys/kernel/ccci/boot", CCCIReady: "md1:4", InterfacePrefix: "ccmni"}
	if err := good.validate(); err != nil {
		t.Fatal(err)
	}
	for _, mut := range []func(*Declaration){
		func(d *Declaration) { d.Schema = 2 },
		func(d *Declaration) { d.Backend = "qldatacall" },
		func(d *Declaration) { d.Helper = "session" },
		func(d *Declaration) { d.CCCIReady = "" },
		func(d *Declaration) { d.InterfacePrefix = "ccmni0/../" },
	} {
		d := good
		mut(&d)
		if d.validate() == nil {
			t.Fatalf("accepted %+v", d)
		}
	}
	if (&Backend{}).Capabilities().Backend != Name {
		t.Fatal("capabilities backend")
	}
	c := (&Backend{}).Capabilities()
	if (session.Request{Schema: 1, Auth: session.Auth{Method: "chap"}, APN: "x"}).Validate(c) != nil {
		t.Fatal("chap refused by contract validation")
	}
	if (session.Request{Schema: 1, Auth: session.Auth{Method: "eap"}, APN: "x"}).Validate(c) == nil {
		t.Fatal("unknown auth accepted by contract validation")
	}
}

func TestUpWithAuthenticationSendsProfileV2(t *testing.T) {
	b, f := backend(t, step{"radio", "", radioOnRd, nil},
		step{"connect", "voda.example\nprofile-v2\n1\n1\n1\nwap\nwap\n", connected, nil})
	r := session.Request{Schema: 1, APN: "voda.example", Auth: session.Auth{Method: "pap", Username: "wap", Password: "wap"}}
	if _, e := b.Up(r); e != nil {
		t.Fatal(e)
	}
	if len(f.steps) != 0 {
		t.Fatal("helper calls not made")
	}
	for _, bad := range []session.Auth{{Method: "pap", Username: "a\nb"}, {Method: "none", Username: "x"}, {Method: "eap"}} {
		b2, _ := backend(t)
		if _, e := b2.Up(session.Request{Schema: 1, APN: "voda.example", Auth: bad}); e == nil {
			t.Fatalf("auth %+v accepted", bad)
		}
	}
	if !contains(b.Capabilities().AuthMethods, "pap-chap") {
		t.Fatal("pap-chap not advertised")
	}
}

func TestUnspecifiedDNSDropped(t *testing.T) {
	zero := strings.Replace(connected, `"dns4":["198.51.100.1","198.51.100.2"]`, `"dns4":["0.0.0.0","198.51.100.2"]`, 1)
	b, _ := backend(t, step{"radio", "", radioOnRd, nil}, step{"connect", "internet.example\n", zero, nil})
	s, e := b.Up(req("internet.example"))
	if e != nil {
		t.Fatal(e)
	}
	if len(s.DNS) != 1 || s.DNS[0] != "198.51.100.2" {
		t.Fatalf("dns %v", s.DNS)
	}
}

func contains(list []string, v string) bool {
	for _, x := range list {
		if x == v {
			return true
		}
	}
	return false
}

func TestProcessFailureCannotBecomeAReportedSession(t *testing.T) {
	for _, body := range []string{"exit 139", "kill -SEGV $$"} {
		b, _ := backend(t)
		script := "#!/bin/sh\necho '" + connected + "'\necho sensitive-diagnostic >&2\n" + body + "\n"
		if err := os.WriteFile(b.Decl.Helper, []byte(script), 0o700); err != nil {
			t.Fatal(err)
		}
		b.Exec = b.run
		_, e := b.call(2*time.Second, "sensitive-password\n", "connect")
		if e == nil || e.Code != "internal" || !e.BlockRestart || e.Retryable {
			t.Fatalf("crash became a modem result: %+v", e)
		}
		if strings.Contains(e.Error(), "sensitive-") {
			t.Fatal("helper diagnostic or input leaked")
		}
	}
}

func TestMissingHelperIsNotModemRejection(t *testing.T) {
	b, _ := backend(t)
	b.Decl.Helper += "-missing"
	b.Exec = b.run
	_, e := b.call(time.Second, "", "radio")
	if e == nil || e.Code != "runtime_unavailable" || !e.BlockRestart {
		t.Fatalf("missing helper: %+v", e)
	}
}

func TestOwnedWorkerFailureExitIsNotACrash(t *testing.T) {
	for _, tc := range []struct {
		name, payload, code string
		retry, block        bool
	}{
		{"modem-refusal", strings.Replace(refused, `"session":null`, `"session":null,"activation_result":1316593`, 1), "connect_failed", true, false},
		{"transport-unavailable", strings.ReplaceAll(refused, "modem_failure", "reply_unavailable"), "runtime_unavailable", true, false},
		{"library-unavailable", strings.ReplaceAll(refused, "modem_failure", "library_api"), "runtime_unavailable", false, true},
		{"malformed-modem-reply", strings.ReplaceAll(refused, "modem_failure", "malformed_reply"), "internal", false, true},
		{"unconfirmed-cleanup", strings.Replace(refused, `"session":null`, `"session":null,"activation_confirmed":true,"cleanup_attempted":true`, 1), "internal", false, true},
		{"positive-output-on-error", connected, "internal", false, true},
		{"positive-facts-in-failure", strings.Replace(refused, `"session":null`, `"session":{"facts":{"cid":1}}`, 1), "internal", false, true},
		{"wrong-operation", strings.Replace(refused, `"operation":"connect"`, `"operation":"disconnect"`, 1), "internal", false, true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			b, _ := backend(t)
			body := "#!/bin/sh\necho '" + tc.payload + "'\necho sensitive-diagnostic >&2\nexit 1\n"
			if err := os.WriteFile(b.Decl.Helper, []byte(body), 0o700); err != nil {
				t.Fatal(err)
			}
			b.Exec = b.run
			_, e := b.call(time.Second, "sensitive-password\n", "connect")
			if e == nil || e.Code != tc.code || e.Retryable != tc.retry || e.BlockRestart != tc.block {
				t.Fatalf("failure classification: %+v", e)
			}
			if strings.Contains(e.Error(), "sensitive-") {
				t.Fatal("helper diagnostic or input leaked")
			}
			if tc.name == "modem-refusal" && !strings.Contains(e.Message, "1316593") {
				t.Fatal("validated modem result was lost")
			}
		})
	}
}

func TestWorkerDeadlineAndMissingExecutable(t *testing.T) {
	for _, tc := range []struct {
		exit  string
		block bool
	}{{"124", false}, {"126", true}, {"127", true}} {
		b, _ := backend(t)
		if err := os.WriteFile(b.Decl.Helper, []byte("#!/bin/sh\nexit "+tc.exit+"\n"), 0o700); err != nil {
			t.Fatal(err)
		}
		b.Exec = b.run
		_, e := b.call(time.Second, "", "radio")
		if e == nil || e.Code != "runtime_unavailable" || e.BlockRestart != tc.block || e.Retryable == tc.block {
			t.Fatalf("exit %s: %+v", tc.exit, e)
		}
	}
}

func TestUnavailableReadDoesNotEnableRadioOrReportDisconnected(t *testing.T) {
	b, f := backend(t)
	unavailable := strings.ReplaceAll(refused, "modem_failure", "reply_unavailable")
	f.steps = []step{{"radio", "", strings.Replace(unavailable, `"operation":"connect"`, `"operation":"radio"`, 1), nil}}
	if _, e := b.Up(req("internet.example")); e == nil || e.Code != "runtime_unavailable" {
		t.Fatalf("unavailable read triggered radio startup: %+v", e)
	}
	f.steps = []step{{"observe 1", "", strings.Replace(unavailable, `"operation":"connect",`, "", 1), nil}}
	if _, e := b.Status("t830:cid1"); e == nil || e.Code != "runtime_unavailable" {
		t.Fatalf("unavailable observation became a disconnected session: %+v", e)
	}
	if len(f.steps) != 0 {
		t.Fatal("expected observation was not made")
	}
}

func passthroughReq(apn string) session.Request {
	r := req(apn)
	r.Mode, r.IPFamily = session.ModePassthrough, "ipv4"
	return r
}

func TestPassthroughOffUnlessDeclared(t *testing.T) {
	b, _ := backend(t)
	if b.Capabilities().PassthroughIPv4 {
		t.Fatal("passthrough offered without the declaration")
	}
	if e := passthroughReq("internet.example").Validate(b.Capabilities()); e == nil || e.Code != "unsupported" {
		t.Fatalf("validated without the capability: %v", e)
	}
	// The backend refuses on its own too, before touching the modem.
	if _, e := b.Up(passthroughReq("internet.example")); e == nil || e.Code != "unsupported" {
		t.Fatalf("up without the capability: %v", e)
	}
}

func TestPassthroughUpStatusAndBackToRouted(t *testing.T) {
	b, f := backend(t, step{"radio", "", radioOnRd, nil}, step{"connect", "internet.example\n", connected, nil})
	b.Decl.PassthroughIPv4 = true
	r := passthroughReq("internet.example")
	if e := r.Validate(b.Capabilities()); e != nil {
		t.Fatal(e)
	}
	s, e := b.Up(r)
	if e != nil {
		t.Fatal(e)
	}
	h := s.Handoff
	if s.Mode != session.ModePassthrough || h == nil || h.Gateway != "192.0.2.1" || h.GatewayPrefixLength != 32 ||
		h.DHCPPrefixLength != 24 || s.IPv4.Address != "192.0.2.10" || s.MTU != 1380 || session.CheckSession(s) != nil {
		t.Fatalf("passthrough session %+v handoff %+v", s, h)
	}
	// Status keeps the recorded mode; a dropped bearer carries no handoff.
	f.steps = []step{{"observe 1", "", observed, nil}}
	if st, e := b.Status(s.ID); e != nil || st.Mode != session.ModePassthrough || st.Handoff == nil || st.Handoff.Gateway != "192.0.2.1" {
		t.Fatalf("status %+v %v", st, e)
	}
	f.steps = []step{{"observe 1", "", strings.Replace(observed, `"ipv4":["192.0.2.10"]`, `"ipv4":[]`, 1), nil}}
	if st, e := b.Status(s.ID); e != nil || st.State != "disconnected" || st.Handoff != nil || session.CheckSession(st) != nil {
		t.Fatalf("dropped %+v %v", st, e)
	}
	// A routed activation replaces the record.
	f.steps = []step{{"radio", "", radioOnRd, nil}, {"connect", "internet.example\n", connected, nil}, {"observe 1", "", observed, nil}}
	if _, e := b.Up(req("internet.example")); e != nil {
		t.Fatal(e)
	}
	if st, e := b.Status(s.ID); e != nil || st.Mode != session.ModeRouted || st.Handoff != nil {
		t.Fatalf("routed after passthrough %+v %v", st, e)
	}
	// A record from a runtime that no longer declares passthrough is read as routed.
	f.steps = []step{{"radio", "", radioOnRd, nil}, {"connect", "internet.example\n", connected, nil}, {"observe 1", "", observed, nil}}
	if _, e := b.Up(r); e != nil {
		t.Fatal(e)
	}
	b.Decl.PassthroughIPv4 = false
	if st, e := b.Status(s.ID); e != nil || st.Mode != session.ModeRouted || st.Handoff != nil {
		t.Fatalf("undeclared record %+v %v", st, e)
	}
}

func TestPassthroughGatewayAndRefusals(t *testing.T) {
	for _, tc := range []struct{ addr, gw string }{{"192.0.2.1", "192.0.2.2"}, {"203.0.113.77", "203.0.113.1"}} {
		s := session.Session{Schema: 1, ID: "t830:cid1", State: "connected", Interface: "ccmni1", MTU: 1380,
			IPv4: &session.IPv4{Address: tc.addr, PrefixLength: 32}}
		if e := handOff(&s); e != nil || s.Handoff.Gateway != tc.gw || session.CheckSession(s) != nil {
			t.Fatalf("%s: %+v %v", tc.addr, s.Handoff, e)
		}
	}
	for name, edit := range map[string]func(string) string{
		"network address": func(r string) string { return strings.Replace(r, "192.0.2.10", "192.0.2.0", 1) },
		"broadcast":       func(r string) string { return strings.Replace(r, "192.0.2.10", "192.0.2.255", 1) },
		"no mtu":          func(r string) string { return strings.Replace(r, `,"mtu4":1380`, "", 1) },
	} {
		b, f := backend(t, step{"radio", "", radioOnRd, nil}, step{"connect", "internet.example\n", edit(connected), nil},
			step{"disconnect 1", "", discOK, nil})
		b.Decl.PassthroughIPv4 = true
		if _, e := b.Up(passthroughReq("internet.example")); e == nil || e.Code != "no_address" {
			t.Fatalf("%s: %v", name, e)
		}
		if len(f.steps) != 0 {
			t.Fatalf("%s: refused session not released", name)
		}
	}
}

func TestDeclarationPassthroughField(t *testing.T) {
	var d Declaration
	if err := json.Unmarshal([]byte(`{"schema":1,"backend":"t830session","passthrough_ipv4":true}`), &d); err != nil || !d.PassthroughIPv4 {
		t.Fatalf("%+v %v", d, err)
	}
}
