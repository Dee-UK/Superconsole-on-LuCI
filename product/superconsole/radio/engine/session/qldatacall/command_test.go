package qldatacall

import (
	"bytes"
	"context"
	"errors"
	"log"
	"os"
	"os/exec"
	"strings"
	"testing"
	"time"

	"modemctl/session"
)

func TestNativeProcessOutcomeIsPreserved(t *testing.T) {
	for _, tc := range []struct {
		name, script, kind string
		exit               int
		signaled           bool
	}{
		{"shell exit139", "exit 139", "exit", 139, false},
		{"actual signal", "ulimit -c 0; kill -SEGV $$", "signal", -1, true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			_, err := run("/bin/sh", "-c", tc.script, "sensitive-argument")
			var failure *commandFailure
			if !errors.As(err, &failure) || failure.Kind != tc.kind || failure.Exit != tc.exit || (failure.Signal != 0) != tc.signaled {
				t.Fatalf("process outcome lost: %#v", failure)
			}
			if strings.Contains(err.Error(), "sensitive-argument") {
				t.Fatal("argument leaked through error")
			}
		})
	}
	_, err := run(t.TempDir()+"/missing-client", "sensitive-argument")
	var missing *commandFailure
	if !errors.As(err, &missing) || missing.Kind != "unavailable" {
		t.Fatalf("missing executable is not unavailable: %v", err)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Millisecond)
	defer cancel()
	err = exec.CommandContext(ctx, "/bin/sleep", "2").Run()
	if failure := processFailure(err, ctx.Err()); failure.Kind != "timeout" {
		t.Fatalf("timeout mistaken for signal/crash: %#v", failure)
	}
}

func TestActivationStopsAtAnyFailedClientOperation(t *testing.T) {
	for _, option := range []string{"--nw_radio_state_get", "--nw_radio_state_set", "--show_sim_status", "--apn_provision_by_sim", "--check_ia", "--check_nw_status", "--data_call_deact", "--data_call_act"} {
		t.Run(operation(option), func(t *testing.T) {
			f := &fake{sim: []string{"QL_SIM_STATUS_COMPLETE_READY"}, provAPN: "example", act: []string{`{"result":0}`}}
			b := backend(t, f)
			if option == "--nw_radio_state_set" {
				b.Decl.RadioClient = "/declared/radio-client"
			}
			failures := 0
			b.Exec = func(name string, args ...string) (string, error) {
				if args[0] == option {
					failures++
					// Partial successful output cannot override a failed process.
					return `{"result":0,"apn":"sensitive-apn"}`, &commandFailure{Kind: "exit", Exit: 139}
				}
				if option == "--nw_radio_state_set" && args[0] == "--nw_radio_state_get" {
					return "0", nil
				}
				return f.exec(name, args...)
			}
			var output bytes.Buffer
			prior := log.Writer()
			log.SetOutput(&output)
			defer log.SetOutput(prior)
			_, err := b.Up(session.Request{Schema: 1, Auth: session.Auth{Username: "sensitive-user", Password: "sensitive-password"}})
			if err == nil || err.Code != "internal" || !err.BlockRestart || err.Retryable || failures != 1 {
				t.Fatalf("failed process retried or misreported: %#v, calls=%d", err, failures)
			}
			if !strings.Contains(output.String(), "exit=139") || !strings.Contains(output.String(), "operation="+operation(option)) {
				t.Fatal("native process diagnostic absent")
			}
			if strings.Contains(err.Error()+output.String(), "sensitive-") {
				t.Fatal("credential/partial-reply leaked into public error or native log")
			}
			if entries, _ := os.ReadDir(b.StateDir); len(entries) != 0 {
				t.Fatal("failed process produced an activation record")
			}
		})
	}
}

func TestTimeoutAndObservedLifecycleLossRemainRetryable(t *testing.T) {
	f := &fake{sim: []string{"QL_SIM_STATUS_COMPLETE_READY"}}
	b := backend(t, f)
	b.Exec = func(string, ...string) (string, error) {
		return "", &commandFailure{Kind: "timeout", Exit: -1}
	}
	if _, err := b.Up(session.Request{Schema: 1}); err == nil || err.Code != "runtime_unavailable" || !err.Retryable || err.BlockRestart {
		t.Fatalf("temporary timeout cannot recover: %#v", err)
	}
	b.Exec = func(string, ...string) (string, error) {
		os.Remove(b.Decl.ReadyFile)
		return "", &commandFailure{Kind: "exit", Exit: 139}
	}
	if _, err := b.Up(session.Request{Schema: 1}); err == nil || err.Code != "runtime_not_ready" || !err.Retryable || err.BlockRestart {
		t.Fatalf("observed runtime loss blocked lifecycle restoration: %#v", err)
	}
}

func TestMalformedAPNIsNotNoAPN(t *testing.T) {
	for _, reply := range []string{"", "null", "{}", `{"apn":null}`, `{"apn":12}`} {
		f := &fake{sim: []string{"QL_SIM_STATUS_COMPLETE_READY"}}
		b := backend(t, f)
		b.Exec = func(name string, args ...string) (string, error) {
			if args[0] == "--apn_provision_by_sim" {
				return reply, nil
			}
			return f.exec(name, args...)
		}
		if _, err := b.Up(session.Request{Schema: 1}); err == nil || err.Code != "internal" || !err.BlockRestart {
			t.Fatalf("malformed catalogue reply became no_apn: %#v", err)
		}
	}
}

func TestFailedSIMObservationRemainsUnknown(t *testing.T) {
	for _, reply := range []string{"", "QL_SIM_STATUS_UNRECOGNISED"} {
		b := backend(t, &fake{})
		b.Exec = func(string, ...string) (string, error) { return reply, nil }
		o, err := b.Observe(context.Background())
		var failure *session.Error
		if !errors.As(err, &failure) || failure.Code != "internal" || o.SIM != "unknown" || o.Cause != "sim_observation_unavailable" {
			t.Fatalf("unknown SIM reply misreported: %#v %v", o, err)
		}
		if e := b.sessionHealth(); e == nil || e.Code != "internal" || !e.BlockRestart {
			t.Fatalf("observation failure became absent SIM: %#v", e)
		}
	}
}

func TestReadOnlyStateModelDoesNotGrantRecovery(t *testing.T) {
	b := backend(t, &fake{})
	b.Decl.CCCIStateModel = "mt6890-md-state-v1"
	if err := os.WriteFile(b.Decl.CCCIBoot, []byte("md1:5\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	b.Exec = func(string, ...string) (string, error) {
		t.Fatal("unready modem queried")
		return "", nil
	}
	ctx := context.Background()
	o, err := b.Observe(ctx)
	if err != nil || o.Runtime != "fault" || o.Cause != "modem_exception" || o.Recoverable {
		t.Fatalf("read-only exception observation lost or enabled reset: %#v %v", o, err)
	}
	if e := b.readyErr(); e == nil || e.Code != "runtime_not_ready" || !strings.Contains(e.Message, "exception") {
		t.Fatalf("native exception collapsed into client/APN failure: %#v", e)
	}
	b.Decl.CCCIStateModel = "unqualified-family"
	o, err = b.Observe(ctx)
	if err != nil || o.Cause == "modem_exception" || o.Recoverable {
		t.Fatalf("unqualified family interpreted or enabled reset: %#v %v", o, err)
	}
}

func TestInvalidReplyDoesNotInventRadioSIMAPNOrRejection(t *testing.T) {
	for _, option := range []string{"--nw_radio_state_get", "--show_sim_status", "--apn_provision_by_sim", "--data_call_act"} {
		t.Run(operation(option), func(t *testing.T) {
			f := &fake{sim: []string{"QL_SIM_STATUS_COMPLETE_READY"}, provAPN: "example", act: []string{`{"result":0}`}}
			b := backend(t, f)
			calls := 0
			b.Exec = func(name string, args ...string) (string, error) {
				if args[0] == option {
					calls++
					return `{"unexpected":"sensitive-value"}`, nil
				}
				return f.exec(name, args...)
			}
			_, err := b.Up(session.Request{Schema: 1})
			if err == nil || err.Code != "internal" || !err.BlockRestart || calls != 1 || strings.Contains(err.Message, "sensitive-value") {
				t.Fatalf("invalid reply misreported or retried: %#v, calls=%d", err, calls)
			}
		})
	}
}

func TestGenuineSDKRejectionRetainsBoundedRetry(t *testing.T) {
	f := &fake{sim: []string{"QL_SIM_STATUS_COMPLETE_READY"}, provAPN: "example", act: []string{`{"result":-55}`}}
	b := backend(t, f)
	_, err := b.Up(session.Request{Schema: 1})
	if err == nil || err.Code != "connect_failed" || !err.Retryable || err.BlockRestart {
		t.Fatalf("SDK rejection lost: %#v", err)
	}
	n := 0
	for _, c := range f.calls {
		if strings.HasPrefix(c, "--data_call_act ") {
			n++
		}
	}
	if n != 5 {
		t.Fatalf("genuine SDK rejection retries=%d, want5", n)
	}
}
