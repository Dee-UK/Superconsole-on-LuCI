package t830

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"regexp"
	"strconv"
	"strings"
	"time"

	v2 "modemctl/contract"
	v3 "modemctl/contract/v3"
	"modemctl/mtkphy"
	"modemctl/providers/mtkendc"
)

const Provider = "mediatek-t830"

var plmnID = regexp.MustCompile(`^[0-9]{5,6}$`)

type response struct {
	OK       bool           `json:"ok"`
	Version  int            `json:"version"`
	Provider string         `json:"provider"`
	Value    any            `json:"value,omitempty"`
	Error    *providerError `json:"error,omitempty"`
}
type providerError struct {
	Code      string `json:"code"`
	Message   string `json:"message"`
	Retryable bool   `json:"retryable"`
}

func reply(v any) response {
	return response{OK: true, Version: v3.Version, Provider: Provider, Value: v}
}
func failure(code, message string, retryable bool) response {
	return response{Version: v3.Version, Provider: Provider, Error: &providerError{code, message, retryable}}
}

type feature struct {
	Kinds    []string `json:"kinds,omitempty"`
	State    string   `json:"state"`
	Reason   string   `json:"reason,omitempty"`
	Slots    []string `json:"slots,omitempty"`
	Readback *bool    `json:"readback,omitempty"`
	Write    string   `json:"write,omitempty"`
	MaxSlots int      `json:"max_slots,omitempty"`
}

// Keep unported controls unavailable; they are not hardware capability findings.
// SIM slot selection is offered only when the platform declares two slots and a
// trusted control adapter; otherwise it is absent (unsupported).
func capabilities(sim *simControl, changes, console bool) any {
	features := map[string]feature{"status": {State: "supported"}, "carriers": {State: "supported"}}
	for _, name := range []string{"mode", "bandLock", "cellLock", "scan", "caWhitelist", "exploration", "at.console", "sms", "sim.pin", "sim.operatorSelect"} {
		features[name] = feature{State: "temporarily_unavailable", Reason: "integration_pending"}
	}
	// A change type is offered only with a trusted adapter and once enabled after its
	// own live test (EnabledFile).
	if changes {
		on, readback := enabled(), true
		for change, name := range map[string]string{ChangeMode: "mode", ChangeBands: "bandLock", ChangeCells: "cellLock"} {
			if on[change] {
				features[name] = feature{State: "supported", Readback: &readback, Write: "classified"}
			}
		}
		// The multi-cell list (celllist.go) is offered with the cell lock: max_slots
		// above one lets the page build a list.
		if on[ChangeCells] {
			f := features["cellLock"]
			f.MaxSlots = listMax
			features["cellLock"] = f
		}
	}
	// The cell survey changes no settings, so it needs no enable step. The CA whitelist
	// changes nothing until the router restarts and keeps the stock package as the undo.
	if changes {
		kinds := []string{"standard"}
		if fi, err := os.Stat("/usr/libexec/superconsole/mipc-network-scan"); err == nil && fi.Mode().IsRegular() && fi.Mode().Perm()&0111 != 0 {
			kinds = append(kinds, "accumulate")
		}
		features["scan"] = feature{State: "supported", Kinds: kinds}
		wlReadback := true
		features["caWhitelist"] = feature{Kinds: []string{"opota", mtkendc.LTECheckCapability}, State: "supported", Readback: &wlReadback, Write: "classified"}
	}
	// SMS (sms.go) uses the same trusted adapter: its fixed sms-* operations.
	if changes {
		features["sms"] = feature{State: "supported", Write: "classified"}
		// Deleting checks each message against a fresh read and reads the storage back.
		deleteReadback := true
		features["sms.delete"] = feature{State: "supported", Readback: &deleteReadback, Write: "classified"}
	}
	if console {
		features["at.console"] = feature{State: "supported", Write: "classified"}
	}
	if sim != nil {
		readback := true
		features["sim.slot"] = feature{State: "supported", Slots: sim.slots, Readback: &readback, Write: "classified"}
	}
	caps := map[string]any{"contract": v3.Version, "provider": Provider, "model": "MediaTek T830", "modem_platform": "MediaTek T830", "features": features}
	if sim != nil {
		if fw := sim.firmware(); fw != "" {
			caps["firmware"] = fw
		}
	}
	return caps
}

func decodeStatus(raw obj) response {
	value, ok := raw["value"].(obj)
	if raw["ok"] != true || !ok {
		return failure("temporarily_unavailable", "The T830 serving read was unavailable.", true)
	}
	buf, err := json.Marshal(value)
	var legacy v2.Status
	if err != nil || json.Unmarshal(buf, &legacy) != nil {
		return failure("backend_unavailable", "The T830 sample could not be decoded.", true)
	}
	if legacy.Operator != nil && !plmnID.MatchString(legacy.Operator.PLMN) {
		legacy.Operator = nil
	}
	status := v3.FromV2(legacy)
	// The heritage eNB, cell and TAC are observed together from the serving read.
	if status.ServingCellID != nil {
		if raw, ok := value["cell_id"].(string); ok {
			if eci, err := strconv.ParseInt(raw, 16, 32); err == nil && eci > 0 && eci < 1<<28 && eci>>8 == status.ServingCellID.Value {
				cell := eci & 255
				status.ServingCellID.NCIOrECI, status.ServingCellID.Cell = &eci, &cell
			}
		}
		if raw, ok := value["tac"].(string); ok && strings.TrimSpace(raw) != "" {
			if n, err := strconv.ParseUint(raw, 16, 16); err == nil {
				tac := int(n)
				status.TAC = &tac
			}
		}
	}
	return reply(status)
}

// Run is the radiod provider boundary. Modem-facing calls are fixed, read-only samples from
// the platform reader and typed operations on the platform control adapter. Arguments never
// become raw modem commands.
func Run(args []string, out io.Writer, read func(context.Context, string) (string, error), sim func() *simControl, changes func() *Changes, at func() controller) int {
	if code, worker := runWorker(changes(), args); worker {
		return code
	}
	var r response
	if cr, handled := runChange(changes(), args); handled {
		r = cr
		goto send
	}
	if mr, handled := runMessages(messagesFor(changes()), args); handled {
		r = mr
		goto send
	}
	switch {
	case len(args) == 1 && args[0] == "capabilities":
		r = reply(capabilities(sim(), changes() != nil, at() != nil))
	case len(args) == 1 && args[0] == "status":
		ctx, cancel := context.WithTimeout(context.Background(), 18*time.Second)
		defer cancel()
		r = decodeStatus(readRadio(ctx, read))
	case len(args) == 2 && args[0] == "get_exploration":
		var input struct {
			Scope string `json:"scope"`
		}
		if json.Unmarshal([]byte(args[1]), &input) != nil {
			r = failure("invalid_input", "Unknown observation scope.", false)
			break
		}
		ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
		defer cancel()
		names := map[string]string{"AT+EDMFAPP=6,4": "carriers", "AT+EDMFAPP=6,11,7": "observe_lte_rate", "AT+EDMFAPP=6,11,11": "observe_nr_rate", "AT+EDMFAPP=6,23": "observe_rlc", "AT+EDMFAPP=6,22": "observe_grants", "AT+EDMFAPP=6,14,7": "observe_lte_rach", "AT+EDMFAPP=6,14,11": "observe_nr_rach", "AT+EDMFAPP=6,15,7": "observe_lte_handover", "AT+EDMFAPP=6,15,11": "observe_nr_handover", "AT+EDMFAPP=6,16,7": "observe_lte_rrc", "AT+EDMFAPP=6,16,11": "observe_nr_rrc", "AT+EDMFAPP=6,17": "observe_scg", "AT+EDMFAPP=6,18": "observe_lte_bler", "AT+EDMFAPP=6,12": "observe_nr_bler"}
		value, err := mtkphy.CollectExploration(func(command string) (string, error) {
			name, ok := names[command]
			if !ok {
				return "", fmt.Errorf("unknown observation")
			}
			return read(ctx, name)
		}, input.Scope, false)
		if err != nil {
			r = failure("invalid_input", "Unknown observation scope.", false)
		} else {
			r = reply(value)
		}
	case len(args) == 1 && args[0] == "get_sim":
		r = getSIM(sim())
	case len(args) == 2 && args[0] == "set_sim_slot":
		r = setSIMSlot(sim(), args[1])
	case len(args) == 2 && args[0] == "at_classify":
		r = atClassify(args[1])
	case len(args) == 2 && args[0] == "at_read":
		r = atRead(at(), args[1])
	case len(args) == 2 && args[0] == "at_write":
		r = atWrite(at(), args[1])
	default:
		r = failure("unsupported", "This T830 operation is not integrated.", false)
	}
send:
	if json.NewEncoder(out).Encode(r) != nil {
		return 1
	}
	// Like the other radiod adapters, an application fault is a structured reply.
	return 0
}

func Main() {
	read := platformReader(DeclarationPath)
	os.Exit(Run(os.Args[1:], os.Stdout, read, func() *simControl { return platformSIM(ControlPath) },
		func() *Changes { return platformChanges(ControlPath, read) }, func() controller { return platformAT(ControlPath) }))
}
