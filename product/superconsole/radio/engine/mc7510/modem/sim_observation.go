package modem

import (
	"context"
	"errors"
	"strings"
)

// ObserveSIM uses the existing serialized read-only AT transport. Availability
// of the query does not establish registration, a usable bearer, or reset safety.
func ObserveSIM(ctx context.Context, m Modem) (state, cause string) {
	if ctx.Err() != nil {
		return "unknown", "observation_cancelled"
	}
	status, err := ReadSIMLock(m)
	if ctx.Err() != nil {
		return "unknown", "observation_cancelled"
	}
	switch {
	case errors.Is(err, ErrRejected):
		// The retained modem has no qualified mapping for +CME ERROR: 10.
		return "unknown", "sim_query_rejected"
	case errors.Is(err, ErrSIMLockNotReported):
		return "unknown", "sim_reply_unrecognized"
	case err != nil:
		return "unknown", "modem_transport_unavailable"
	}
	switch status {
	case "READY":
		return "ready", ""
	case "SIM PIN":
		return "pin", ""
	case "SIM PUK":
		return "puk", ""
	default:
		return "restricted", "sim_restricted"
	}
}

// ErrSIMLockNotReported identifies a successful transport exchange that did not
// yield exactly one recognized, complete lock status.
var ErrSIMLockNotReported = errors.New("SIM lock state was not reported")

// ReadSIMLock returns the public lock status token from a single serialized
// read-only query. It never returns raw modem text or SIM credentials.
func ReadSIMLock(m Modem) (string, error) {
	text, err := m.Query("AT+CPIN?")
	if errors.Is(err, ErrRejected) {
		return "", ErrRejected
	}
	if err != nil {
		return "", errors.New("SIM lock query transport unavailable")
	}
	if finalResult(text) != "OK" {
		return "", ErrSIMLockNotReported
	}

	var status string
	for _, line := range strings.Split(text, "\n") {
		line = strings.TrimSpace(line)
		if line == "OK" {
			break
		}
		value, ok := strings.CutPrefix(line, "+CPIN:")
		if !ok {
			continue
		}
		if status != "" || strings.TrimSpace(value) == "" {
			return "", ErrSIMLockNotReported
		}
		status = strings.TrimSpace(value)
	}
	switch status {
	case "READY", "SIM PIN", "SIM PUK", "SIM PIN2", "SIM PUK2",
		"PH-SIM PIN", "PH-FSIM PIN", "PH-FSIM PUK", "PH-NET PIN", "PH-NET PUK",
		"PH-NETSUB PIN", "PH-NETSUB PUK", "PH-SP PIN", "PH-SP PUK",
		"PH-CORP PIN", "PH-CORP PUK":
		return status, nil
	default:
		return "", ErrSIMLockNotReported
	}
}
