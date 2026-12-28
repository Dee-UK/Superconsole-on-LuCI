package qldatacall

import (
	"errors"
	"log"

	"modemctl/session"
)

// Keep the provider's operation names and policy here; process outcomes are shared.
type commandFailure = session.ProcessFailure

func processFailure(err, contextError error) *commandFailure {
	return session.ClassifyProcessFailure(err, contextError)
}

func operation(option string) string {
	switch option {
	case "--data_call_act":
		return "activation"
	case "--data_call_deact":
		return "deactivation"
	case "--nw_radio_state_get":
		return "radio_read"
	case "--nw_radio_state_set":
		return "radio_enable"
	case "--show_sim_status":
		return "sim_read"
	case "--apn_provision_by_sim":
		return "apn_provision"
	case "--check_ia":
		return "attach_check"
	case "--check_nw_status":
		return "network_check"
	}
	return "unknown"
}

func commandError(option string, err error) *session.Error {
	var failure *commandFailure
	if !errors.As(err, &failure) {
		failure = processFailure(err, nil)
	}
	op := operation(option)
	log.Printf("vendor_client operation=%s failure=%s exit=%d signal=%d", op, failure.Kind, failure.Exit, failure.Signal)
	if failure.Kind == "unavailable" {
		return session.Errorf("runtime_unavailable", false, true, "Vendor client is unavailable during %s.", op)
	}
	if failure.Kind == "timeout" {
		return session.Errorf("runtime_unavailable", true, false, "Vendor client timed out during %s.", op)
	}
	// A crashing or invalid executable is not a modem rejection. Stop automatic
	// activation retries; changing radio modes or APNs cannot repair this process.
	return session.Errorf("internal", false, true, "Vendor client failed during %s (%s, exit=%d, signal=%d).", op, failure.Kind, failure.Exit, failure.Signal)
}

func (b *Backend) execute(client string, args ...string) (string, *session.Error) {
	if readiness := b.readyErr(); readiness != nil {
		return "", readiness
	}
	out, err := b.Exec(client, args...)
	if err != nil {
		option := ""
		if len(args) != 0 {
			option = args[0]
		}
		failure := commandError(option, err)
		// Preserve the process outcome in native logs while allowing an observed
		// modem lifecycle loss or administrative stop to drive its normal retry
		// policy. Neither observation proves what caused the other.
		if readiness := b.readyErr(); readiness != nil {
			return "", readiness
		}
		return "", failure
	}
	if readiness := b.readyErr(); readiness != nil {
		return "", readiness
	}
	return out, nil
}

func invalidReply(option string) *session.Error {
	op := operation(option)
	log.Printf("vendor_client operation=%s failure=invalid_reply", op)
	return session.Errorf("internal", false, true, "Vendor client returned an invalid response during %s.", op)
}
