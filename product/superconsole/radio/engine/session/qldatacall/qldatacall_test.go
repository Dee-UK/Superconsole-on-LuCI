package qldatacall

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

func TestDownPreservesActivationOnKnownClientFailure(t *testing.T) {
	for _, tc := range []struct {
		name, output string
		transport    error
		failed       bool
	}{
		{"transport", "", errors.New("client unavailable"), true},
		{"json-negative", `result: {"result":-1013}`, nil, true},
		{"bad-result", `{"result":"unknown"}`, nil, true},
		{"negative-ret", "ret = -3", nil, true},
		{"negative-scalar", "-1", nil, true},
		{"text-failure", "FAILED", nil, true},
		{"json-success", `{"result":0}`, nil, false},
		{"ret-success", "ret=0", nil, false},
		{"legacy-silent-success", "", nil, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			b := backend(t, &fake{})
			b.Decl.PassthroughIPv4 = true
			id := "ql:1." + strings.Repeat("a", 32)
			if err := b.save(session.Session{ID: id, State: "connected"}); err != nil {
				t.Fatal(err)
			}
			before, _ := os.ReadFile(b.path(id))
			b.Exec = func(_ string, args ...string) (string, error) {
				if strings.Join(args, " ") != "--data_call_deact 1" {
					t.Fatalf("unexpected operation: %v", args)
				}
				return tc.output, tc.transport
			}
			err := b.Down(id)
			after, readErr := os.ReadFile(b.path(id))
			if tc.failed {
				if err == nil || readErr != nil || string(before) != string(after) {
					t.Fatalf("failed disconnect lost activation: %v %v", err, readErr)
				}
			} else if err != nil || !os.IsNotExist(readErr) {
				t.Fatalf("successful disconnect did not remove activation: %v %v", err, readErr)
			}
		})
	}
}

func TestFailedPreactivationDisconnectPreservesPreviousIdentity(t *testing.T) {
	f := &fake{sim: []string{"QL_SIM_STATUS_COMPLETE_READY"}, provAPN: "example"}
	b := backend(t, f)
	b.Decl.PassthroughIPv4 = true
	id := "ql:1." + strings.Repeat("b", 32)
	if err := b.save(session.Session{ID: id, State: "connected"}); err != nil {
		t.Fatal(err)
	}
	before, _ := os.ReadFile(b.path(id))
	b.Exec = func(client string, args ...string) (string, error) {
		if args[0] == "--data_call_deact" {
			return "", errors.New("disconnect transport failed")
		}
		return f.exec(client, args...)
	}
	if _, err := b.Up(session.Request{Schema: 1, IPFamily: "ipv4", Mode: session.ModePassthrough}); err == nil {
		t.Fatal("activation proceeded after disconnect failure")
	}
	after, err := os.ReadFile(b.path(id))
	if err != nil || string(before) != string(after) {
		t.Fatal("failed preactivation disconnect retired the previous identity")
	}
}

// fake answers like the accepted RG500L client, recording the calls in order.
type fake struct {
	calls   []string
	sim     []string
	act     []string
	provAPN string
}

func (f *fake) exec(_ string, args ...string) (string, error) {
	f.calls = append(f.calls, strings.Join(args, " "))
	switch args[0] {
	case "--show_sim_status":
		if len(f.sim) > 1 {
			s := f.sim[0]
			f.sim = f.sim[1:]
			return s, nil
		}
		return f.sim[0], nil
	case "--apn_provision_by_sim":
		return `ql: {"apn":"` + f.provAPN + `","auth_type":"1","protocol":"3"}`, nil
	case "--nw_radio_state_get":
		return "2", nil
	case "--data_call_act":
		r := f.act[0]
		if len(f.act) > 1 {
			f.act = f.act[1:]
		}
		return "result: " + r, nil
	}
	return "", nil
}

func backend(t *testing.T, f *fake) *Backend {
	d := t.TempDir()
	client := filepath.Join(d, "ql_datacall")
	os.WriteFile(client, []byte("#!/bin/sh\n"), 0o755)
	os.WriteFile(filepath.Join(d, "ready"), nil, 0o644)
	os.WriteFile(filepath.Join(d, "boot"), []byte("md1:4\n"), 0o644)
	return &Backend{StateDir: filepath.Join(d, "state"), Sleep: func(time.Duration) {}, Exec: f.exec,
		Decl: Declaration{Schema: 1, Runtime: "rg500l", Backend: Name, Client: client,
			ReadyFile: filepath.Join(d, "ready"), ThermalStopFile: filepath.Join(d, "thermal-stopped"),
			CCCIBoot: filepath.Join(d, "boot"), CCCIReady: "md1:4"}}
}

const ok = `{"result":0,"ifname":"ccmni0","v4_addr":"198.51.100.2","v4_mask":"28","v4_gw":"198.51.100.1","v4_dns1":"192.0.2.53"}`

func TestUpProvisionedFromSIM(t *testing.T) {
	f := &fake{sim: []string{"QL_SIM_STATUS_COMPLETE_READY"}, act: []string{ok}, provAPN: "three.co.uk"}
	b := backend(t, f)
	s, e := b.Up(session.Request{Schema: 1})
	if e != nil {
		t.Fatal(e)
	}
	if s.Interface != "ccmni0" || s.IPv4.PrefixLength != 28 || s.IPv4.Gateway != "198.51.100.1" || !s.APNFromSIM || s.APN != "three.co.uk" || !sessionIDRE.MatchString(s.ID) {
		t.Fatalf("session %+v", s)
	}
	// Observe radio and a complete SIM before automatic APN discovery.
	want := []string{"--nw_radio_state_get", "--show_sim_status", "--apn_provision_by_sim", "--check_ia three.co.uk 3 3   1 0xfffdffff", "--check_nw_status", "--data_call_deact 1", "--data_call_act"}
	j := 0
	for _, c := range f.calls {
		if j < len(want) && strings.HasPrefix(c, want[j]) {
			j++
		}
	}
	if j != len(want) {
		t.Fatalf("call order %q", f.calls)
	}
	if st, e := b.Status(s.ID); e != nil || st.ID != s.ID {
		t.Fatalf("status %v %v", st, e)
	}
	if e := b.Down(s.ID); e != nil || f.calls[len(f.calls)-1] != "--data_call_deact 1" {
		t.Fatalf("down %v %q", e, f.calls)
	}
}

func TestUpAcceptsNumericMask(t *testing.T) {
	// RG600L's client prints v4_mask as a number; it must not fall back to /32.
	numeric := strings.Replace(ok, `"v4_mask":"28"`, `"v4_mask":29`, 1)
	f := &fake{sim: []string{"QL_SIM_STATUS_COMPLETE_READY"}, act: []string{numeric}, provAPN: "three.co.uk"}
	s, e := backend(t, f).Up(session.Request{Schema: 1})
	if e != nil {
		t.Fatal(e)
	}
	if s.IPv4.PrefixLength != 29 || s.IPv4.Gateway != "198.51.100.1" {
		t.Fatalf("session %+v", s.IPv4)
	}
}

func TestIPv6OnlyAnswerAsksOnceForIPv4(t *testing.T) {
	v6only := `{"result":0,"ifname":"ccmni1","v4_addr":"","v6_addr":"2001:db8::2"}`
	for _, tc := range []struct {
		name, family string
		act          []string
		code         string
		types        []string
	}{
		{"granted", "", []string{v6only, ok}, "", []string{`"ip_type":3`, `"ip_type":1`}},
		{"still without IPv4", "", []string{v6only}, "no_address", []string{`"ip_type":3`, `"ip_type":1`}},
		{"IPv4 was requested", "ipv4", []string{v6only}, "no_address", []string{`"ip_type":1`}},
		{"IPv4 at once", "", []string{ok}, "", []string{`"ip_type":3`}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			f := &fake{sim: []string{"QL_SIM_STATUS_COMPLETE_READY"}, act: tc.act, provAPN: "example"}
			s, err := backend(t, f).Up(session.Request{Schema: 1, IPFamily: tc.family})
			if tc.code == "" && (err != nil || s.IPv4 == nil || s.Interface != "ccmni0") || tc.code != "" && (err == nil || err.Code != tc.code) {
				t.Fatalf("session %+v, error %v", s, err)
			}
			var calls []string // activations, each after its own disconnect
			for i, c := range f.calls {
				if strings.HasPrefix(c, "--data_call_act") {
					if f.calls[i-1] != "--data_call_deact 1" {
						t.Fatalf("activation without a disconnect first: %q", f.calls)
					}
					calls = append(calls, c)
				}
			}
			if len(calls) != len(tc.types) {
				t.Fatalf("%d activations, want %d", len(calls), len(tc.types))
			}
			for i, want := range tc.types {
				if !strings.Contains(calls[i], want) {
					t.Fatalf("activation %d: %s, want %s", i, calls[i], want)
				}
			}
		})
	}
}

func TestAutomaticAPNErrorsKeepRuntimeAndSIMResults(t *testing.T) {
	for _, tc := range []struct {
		name, status, want        string
		unready, provision, block bool
	}{
		{"CCCI unready", "QL_SIM_STATUS_SIM_PUK", "runtime_not_ready", true, false, false},
		{"no SIM", "QL_SIM_STATUS_NOT_INSERT", "sim_not_ready", false, false, false},
		{"SIM locked", "QL_SIM_STATUS_SIM_PUK", "sim_puk_locked", false, false, true},
		{"ready SIM with no catalogue match", "QL_SIM_STATUS_COMPLETE_READY", "no_apn", false, true, true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			f := &fake{sim: []string{tc.status}}
			b := backend(t, f)
			if tc.unready {
				if err := os.WriteFile(b.Decl.CCCIBoot, []byte("md1:0\n"), 0o644); err != nil {
					t.Fatal(err)
				}
			}
			_, err := b.Up(session.Request{Schema: 1})
			if err == nil || err.Code != tc.want || err.BlockRestart != tc.block {
				t.Fatalf("got %v, want %s (block=%t)", err, tc.want, tc.block)
			}
			calls := strings.Join(f.calls, "\n")
			if strings.Contains(calls, "--apn_provision_by_sim") != tc.provision || tc.unready && len(f.calls) != 0 {
				t.Fatalf("unexpected vendor calls %q", calls)
			}
		})
	}
}

func TestAutomaticAPNAfterSIMInsertionWithoutConfigurationChange(t *testing.T) {
	f := &fake{sim: []string{"QL_SIM_STATUS_NOT_INSERT"}, act: []string{ok}, provAPN: "test.example"}
	b := backend(t, f)
	request := session.Request{Schema: 1}
	if _, err := b.Up(request); err == nil || err.Code != "sim_not_ready" || !err.Retryable || err.BlockRestart {
		t.Fatalf("absent SIM must allow an unchanged request to retry: %v", err)
	}
	for _, call := range f.calls {
		if call == "--apn_provision_by_sim" {
			t.Fatal("queried the carrier catalogue without a ready SIM")
		}
	}
	f.sim = []string{"QL_SIM_STATUS_COMPLETE_READY"}
	if result, err := b.Up(request); err != nil || !result.APNFromSIM || result.APN != "test.example" {
		t.Fatalf("same request after SIM insertion: %+v, %v", result, err)
	}
}

func TestRetriesThenFails(t *testing.T) {
	f := &fake{sim: []string{"QL_SIM_STATUS_READY"}, act: []string{`{"result":-1013}`}}
	_, e := backend(t, f).Up(session.Request{Schema: 1, APN: "internet"})
	if e == nil || e.Code != "connect_failed" {
		t.Fatalf("%v", e)
	}
	n := 0
	for _, c := range f.calls {
		if strings.HasPrefix(c, "--data_call_act") {
			n++
		}
	}
	if n != 5 {
		t.Fatalf("%d activation attempts, want 5", n)
	}
}

func TestRefusals(t *testing.T) {
	for name, tc := range map[string]struct {
		f    *fake
		mod  func(*Backend)
		code string
	}{
		"pin":     {&fake{sim: []string{"QL_SIM_STATUS_SIM_PIN"}}, nil, "sim_pin_locked"},
		"bad if":  {&fake{sim: []string{"QL_SIM_STATUS_READY"}, act: []string{`{"result":0,"ifname":"eth0","v4_addr":"192.0.2.4"}`}}, nil, "bad_interface"},
		"no addr": {&fake{sim: []string{"QL_SIM_STATUS_READY"}, act: []string{`{"result":0,"ifname":"ccmni1"}`}}, nil, "no_address"},
		"thermal": {&fake{sim: []string{"QL_SIM_STATUS_READY"}}, func(b *Backend) { os.WriteFile(b.Decl.ThermalStopFile, nil, 0o644) }, "thermal_stop"},
		"no rt":   {&fake{sim: []string{"QL_SIM_STATUS_READY"}}, func(b *Backend) { os.Remove(b.Decl.Client) }, "runtime_unavailable"},
		"not rdy": {&fake{sim: []string{"QL_SIM_STATUS_READY"}}, func(b *Backend) { os.Remove(b.Decl.ReadyFile) }, "runtime_not_ready"},
	} {
		b := backend(t, tc.f)
		if tc.mod != nil {
			tc.mod(b)
		}
		if _, e := b.Up(session.Request{Schema: 1, APN: "internet"}); e == nil || e.Code != tc.code {
			t.Fatalf("%s: %v", name, e)
		}
	}
	if e := backend(t, &fake{}).Down("sim:1"); e == nil || e.Code != "invalid_argument" {
		t.Fatalf("foreign id accepted: %v", e)
	}
}

func TestPassthroughActivation(t *testing.T) {
	for _, tc := range []struct {
		offset, gateway string
		prefix          int
	}{
		{"0", "198.51.100.2", 8},
		{"255", "198.51.100.1", 16},
		{"253", "198.51.100.251", 28},
		{"2", "198.51.100.4", 28},
		{"5", "198.51.100.1", 28},
		{"invalid", "", 0},
	} {
		t.Run(tc.offset, func(t *testing.T) {
			reply := strings.TrimSuffix(ok, "}")
			reply = strings.Replace(reply, "198.51.100.2", "198.51.100.10", 1)
			reply += `,"odu_addr":"198.51.100.1","odu_dhcp_offset":"` + tc.offset + `","mtu":1428}`
			var response map[string]any
			if err := json.Unmarshal([]byte(reply), &response); err != nil {
				t.Fatal(err)
			}
			planned, _, valid := handoff(response, "198.51.100.10")
			if tc.gateway != "" && (!valid || planned.Gateway != tc.gateway || planned.GatewayPrefixLength != tc.prefix) {
				t.Fatalf("unexpected offset calculation: %+v", planned)
			}
			f := &fake{sim: []string{"QL_SIM_STATUS_READY"}, act: []string{reply}}
			b := backend(t, f)
			b.Decl.PassthroughIPv4 = true
			s, err := b.Up(session.Request{Schema: 1, Mode: session.ModePassthrough, IPFamily: "ipv4", APN: "internet"})
			if !strings.Contains(strings.Join(f.calls, "\n"), `"mode":3`) {
				t.Fatal("mode 3 was not requested")
			}
			if tc.offset != "5" {
				if err == nil || err.Code != "no_address" || f.calls[len(f.calls)-1] != "--data_call_deact 1" {
					t.Fatalf("invalid handoff was not released: %v, %v", err, f.calls)
				}
				return
			}
			if err != nil || s.Mode != session.ModePassthrough || s.Handoff == nil ||
				s.Handoff.Gateway != tc.gateway || s.Handoff.GatewayPrefixLength != tc.prefix ||
				s.Handoff.DHCPPrefixLength != 24 || s.MTU != 1428 || s.IPv4.Gateway != "" {
				t.Fatalf("unexpected handoff: %+v, %v", s, err)
			}
			// A disappearance must not advertise a lease as current. Use a
			// synthetic device name so the check is independent of the host.
			s.Interface = "missing_sc_test"
			b.save(s)
			status, statusErr := b.Status(s.ID)
			if statusErr != nil || status.State != "disconnected" || status.Handoff != nil || session.CheckSession(status) != nil {
				t.Fatalf("handoff survived carrier disappearance: %+v, %v", status, statusErr)
			}

		})
	}
}

func TestPassthroughRequiresCapability(t *testing.T) {
	f := &fake{}
	b := backend(t, f)
	_, err := b.Up(session.Request{Schema: 1, Mode: session.ModePassthrough, IPFamily: "ipv4"})
	if err == nil || err.Code != "unsupported" || len(f.calls) != 0 {
		t.Fatalf("unsupported request touched the modem: %v, %v", err, f.calls)
	}
}

func TestSwitchingModesRejectsStaleTeardown(t *testing.T) {
	public := strings.TrimSuffix(ok, "}") + `,"odu_addr":"198.51.100.1","odu_dhcp_offset":5,"mtu":1428}`
	f := &fake{sim: []string{"QL_SIM_STATUS_READY"}, act: []string{ok, public, ok}}
	b := backend(t, f)
	b.Decl.PassthroughIPv4 = true
	req := session.Request{Schema: 1, IPFamily: "ipv4", APN: "internet"}
	first, err := b.Up(req)
	if err != nil {
		t.Fatal(err)
	}
	req.Mode = session.ModePassthrough
	second, err := b.Up(req)
	if err != nil {
		t.Fatal(err)
	}
	req.Mode = session.ModeRouted
	third, err := b.Up(req)
	if err != nil {
		t.Fatal(err)
	}
	if first.ID == second.ID || third.ID == second.ID || third.ID == first.ID {
		t.Fatal("an activation reused a prior session identity")
	}
	calls := len(f.calls)
	for _, id := range []string{first.ID, second.ID, "ql:1"} {
		if err := b.Down(id); err != nil || len(f.calls) != calls {
			t.Fatalf("stale teardown reached the modem for %s: %v", id, err)
		}
		if _, err := b.Status(id); err == nil || err.Code != "not_found" {
			t.Fatalf("obsolete activation %s is still visible: %v", id, err)
		}
	}
	if err := b.Down(third.ID); err != nil || len(f.calls) != calls+1 || f.calls[calls] != "--data_call_deact 1" {
		t.Fatalf("current activation was not deactivated: %v", err)
	}
}

func TestUnreadyRuntimeDoesNotOccupyRecoveryExecutor(t *testing.T) {
	f := &fake{sim: []string{"QL_SIM_STATUS_SIM_PUK"}}
	b := backend(t, f)
	os.Remove(b.Decl.ReadyFile)
	b.Sleep = func(time.Duration) { t.Fatal("unready runtime occupied the executor") }
	if _, e := b.Up(session.Request{Schema: 1}); e == nil || e.Code != "runtime_not_ready" || e.BlockRestart {
		t.Fatalf("%v", e)
	}
	if len(f.calls) != 0 {
		t.Fatal("unready runtime queried SDK", f.calls)
	}
}

func TestCachedSessionCannotHideSIMRemovalOrRuntimeLoss(t *testing.T) {
	f := &fake{sim: []string{"QL_SIM_STATUS_NOT_INSERT"}}
	b := backend(t, f)
	if e := b.save(session.Session{Schema: 1, ID: "ql:1", State: "connected", Interface: "lo", StatusSource: "cached"}); e != nil {
		t.Fatal(e)
	}
	if _, e := b.Status("ql:1"); e == nil || e.Code != "sim_not_ready" || e.BlockRestart {
		t.Fatalf("absent SIM: %v", e)
	}
	os.Remove(b.Decl.ReadyFile)
	f.calls = nil
	if _, e := b.Status("ql:1"); e == nil || e.Code != "runtime_not_ready" {
		t.Fatalf("unready runtime: %v", e)
	}
	if len(f.calls) != 0 {
		t.Fatal("unready runtime queried SIM")
	}
}

func TestDeclaredRadioEnableReusesNativePrimitiveAndRequiresReadback(t *testing.T) {
	for _, reachesOn := range []bool{false, true} {
		f := &fake{sim: []string{"QL_SIM_STATUS_COMPLETE_READY"}, act: []string{ok}, provAPN: "example"}
		b := backend(t, f)
		b.Decl.RadioClient = "/runtime/mipc_wan_cli"
		reads, writes := 0, 0
		b.Exec = func(name string, args ...string) (string, error) {
			if args[0] == "--nw_radio_state_set" {
				writes++
				if name != b.Decl.RadioClient || strings.Join(args, " ") != "--nw_radio_state_set 1" {
					t.Fatal("wrong provider translation")
				}
				return "accepted", nil
			}
			if args[0] == "--nw_radio_state_get" {
				reads++
				if reachesOn && reads > 1 {
					return "2", nil
				}
				return "0", nil
			}
			return f.exec(name, args...)
		}
		_, e := b.Up(session.Request{Schema: 1})
		if writes != 1 {
			t.Fatalf("enable requests=%d", writes)
		}
		if reachesOn && e != nil || !reachesOn && (e == nil || e.Code != "radio_off") {
			t.Fatalf("readback=%t result=%v", reachesOn, e)
		}
		if !reachesOn && len(f.calls) != 0 {
			t.Fatal("RF-off runtime queried SIM/APN")
		}
	}
}

func TestRoutedRecoveryRejectsDelayedPreResetTeardown(t *testing.T) {
	f := &fake{sim: []string{"QL_SIM_STATUS_READY"}, act: []string{ok}}
	b := backend(t, f)
	request := session.Request{Schema: 1, APN: "example"}
	before, e := b.Up(request)
	if e != nil {
		t.Fatal(e)
	}
	after, e := b.Up(request)
	if e != nil {
		t.Fatal(e)
	}
	if before.ID == after.ID {
		t.Fatal("routed activation reused identity")
	}
	calls := len(f.calls)
	for _, old := range []string{before.ID, "ql:1"} {
		if e := b.Down(old); e != nil || len(f.calls) != calls {
			t.Fatal("old teardown reached recovered bearer", old, e)
		}
	}
}
