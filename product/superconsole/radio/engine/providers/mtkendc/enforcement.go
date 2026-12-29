// Package mtkendc controls the named EN-DC list gate on MediaTek radios.
// The number used in firmware documentation is not a portable array index.
package mtkendc

import (
	"crypto/sha256"
	"fmt"
	"regexp"
	"strings"
	"time"

	"modemctl/contract"
	"modemctl/control"
)

const (
	Kind               = "wl_endc"
	Query              = "endc_enforcement"
	Capability         = "endc-enforcement"
	FallbackCapability = "endc-fallback"
	LTECheckCapability = "endc-lte-check"
	LTECheckRead       = `AT+ESBP=7,"SBP_ENDC_BC_CHECK_LTE_CA_REPORTED"`
	LTECheckSet        = `AT+ESBP=5,"SBP_ENDC_BC_CHECK_LTE_CA_REPORTED",`
	FlagRead           = `AT+ESBP=7,"SBP_CONFIG_ENDC_COMB_BY_SBPID"`
	FallbackRead       = `AT+ESBP=7,"SBP_NR_CA_WHITE_LIST_FALLBACK"`
	ListRead           = "AT+ECACOMB=0,2"
	flagSet            = `AT+ESBP=5,"SBP_CONFIG_ENDC_COMB_BY_SBPID",`
	fallbackSet        = `AT+ESBP=5,"SBP_NR_CA_WHITE_LIST_FALLBACK",`
)

type Exchange func(string) (string, error)

type State struct {
	Enabled  *bool  `json:"enabled,omitempty"`
	LTECheck *bool  `json:"lte_check,omitempty"`
	Fallback *bool  `json:"fallback,omitempty"`
	Entries  *int   `json:"entries,omitempty"`
	Revision string `json:"revision"`
}

var (
	bit         = regexp.MustCompile(`^\+ESBP:[ \t]*([01])$`)
	list        = regexp.MustCompile(`^\+ECACOMB:[ \t]*"([^"]*)"$`)
	combination = regexp.MustCompile(`^(b[1-9][0-9]{0,2}[A-F]{1,2}-){1,5}n[1-9][0-9]{0,2}[A-Q]{1,2}(-n[1-9][0-9]{0,2}[A-Q]{1,2}){0,2}$`)
)

// Accept an optional echo and a complete final result. A timeout or an
// unsupported query must never turn into a false "disabled" readback.
func (x Exchange) response(cmd string) (string, bool) {
	raw, err := x(cmd)
	raw = strings.TrimSpace(strings.TrimPrefix(strings.TrimSpace(raw), cmd))
	lines := strings.Split(raw, "\n")
	if err != nil || strings.TrimSpace(lines[len(lines)-1]) != "OK" || strings.Contains(raw, "ERROR") {
		return "", false
	}
	return strings.TrimSpace(strings.Join(lines[:len(lines)-1], "\n")), true
}

func (x Exchange) flag(cmd string) *bool {
	body, ok := x.response(cmd)
	m := bit.FindStringSubmatch(body)
	if !ok || m == nil {
		return nil
	}
	on := m[1] == "1"
	return &on
}

func (x Exchange) whitelist() (*int, string) {
	body, ok := x.response(ListRead)
	m := list.FindStringSubmatch(body)
	if !ok || m == nil {
		return nil, ""
	}
	text := strings.NewReplacer("\r", "", "\n", "").Replace(m[1])
	n := 0
	if text != "" {
		for _, row := range strings.Split(text, ";") {
			if !combination.MatchString(row) {
				return nil, ""
			}
			n++
		}
	}
	return &n, text
}

// The LTE reporting check is independent of native EN-DC list support.
func (x Exchange) Read() (State, error) {
	s := State{Enabled: x.flag(FlagRead), LTECheck: x.flag(LTECheckRead)}
	if s.Enabled == nil && s.LTECheck == nil {
		return State{}, fmt.Errorf("EN-DC settings unavailable")
	}
	var text string
	if s.Enabled != nil {
		s.Entries, text = x.whitelist()
		s.Fallback = x.flag(FallbackRead)
	}
	value := func(b *bool) string {
		if b == nil {
			return "?"
		}
		return fmt.Sprint(*b)
	}
	// Bind a confirmation to every known switch and the actual saved rows.
	s.Revision = fmt.Sprintf("%x", sha256.Sum256([]byte(fmt.Sprintf("%s/%s/%s/%t/%s", value(s.Enabled), value(s.Fallback), value(s.LTECheck), s.Entries != nil, text))))
	return s, nil
}

var revision = regexp.MustCompile("^[0-9a-f]{64}$")

type setting struct {
	key, name, read, set string
	current              *bool
}

func (s State) settings() []setting {
	return []setting{
		{"enabled", "Whitelist enforcement", FlagRead, flagSet, s.Enabled},
		{"fallback", "Fallback matching", FallbackRead, fallbackSet, s.Fallback},
		{"lte_check", "LTE CA reporting check", LTECheckRead, LTECheckSet, s.LTECheck},
	}
}

func (s State) parseChange(data map[string]any) (setting, bool, error) {
	rev, _ := data["revision"].(string)
	if len(data) == 2 && revision.MatchString(rev) {
		for _, sw := range s.settings() {
			if want, ok := data[sw.key].(bool); ok {
				return sw, want, nil
			}
		}
	}
	return setting{}, false, control.Refusal{Code: "invalid_request", Message: "Refresh the EN-DC switches and change one setting at a time."}
}

func Plan(data map[string]any) (control.Operation, error) {
	sw, _, err := (State{}).parseChange(data)
	if err != nil {
		return control.Operation{}, err
	}
	summary := "Change EN-DC " + strings.ToLower(sw.name) + " and restart the radio."
	return control.Operation{Kind: Kind, Data: data, Guard: 5 * time.Minute, Disrupts: true, Settle: 90 * time.Second,
		Summary: []string{summary}}, nil
}

// Apply runs inside the provider's serialized radio job. Only the named
// switch is writable. Neither drafts nor an arbitrary AT payload are accepted.
func (x Exchange) Apply(data map[string]any) contract.Outcome {
	return x.apply(data, x.restart)
}

func (x Exchange) apply(data map[string]any, restart func() contract.Outcome) contract.Outcome {
	failed := func(msg string) contract.Outcome { return contract.Outcome{Result: contract.ResultFailed, Detail: msg} }
	unknown := func(msg string) contract.Outcome {
		return contract.Outcome{Result: contract.ResultUnknown, Detail: msg}
	}
	_, _, err := (State{}).parseChange(data)
	if err != nil {
		return failed("Invalid EN-DC switch request.")
	}
	s, err := x.Read()
	if err != nil || data["revision"] != s.Revision {
		return failed("EN-DC settings changed or could not be read. Refresh and review them.")
	}
	sw, want, _ := s.parseChange(data)
	if sw.current == nil {
		return failed(sw.name + " could not be read. No change made.")
	}
	if want == *sw.current {
		return contract.Outcome{Result: contract.ResultVerified, Detail: "Already in the requested state. No restart was needed."}
	}
	if sw.key == "enabled" && want && (s.Entries == nil || *s.Entries == 0) {
		return failed("Read a non-empty stored EN-DC whitelist before enabling enforcement.")
	}
	if !x.radio("1") {
		return failed("Could not confirm the radio was on. No change made.")
	}
	value := "0"
	if want {
		value = "1"
	}
	_, ack := x.response(sw.set + value)
	got := x.flag(sw.read)
	if got == nil {
		return unknown("Switch readback unavailable after the write. Radio was not restarted. Refresh before retrying.")
	}
	if *got != want {
		return failed("Switch readback did not match. Radio was not restarted.")
	}
	// A response can be lost after a successful write. Only a positive
	// readback authorizes the already confirmed restart.
	if result := restart(); result.Result != contract.ResultVerified {
		return unknown("Switch changed. " + result.Detail)
	}
	got = x.flag(sw.read)
	if got == nil || *got != want {
		return unknown("Radio restarted but the requested switch state could not be verified. Refresh before retrying.")
	}
	for _, other := range s.settings() {
		if other.key == sw.key || other.current == nil {
			continue
		}
		if got := x.flag(other.read); got == nil || *got != *other.current {
			return unknown(sw.name + " verified, but " + other.name + " could not be confirmed unchanged.")
		}
	}
	detail := sw.name + " verified after radio restart. Service may take longer to return."
	if !ack {
		detail = "Write acknowledgement missing. " + detail
	}
	return contract.Outcome{Result: contract.ResultVerified, Detail: detail}
}

func (x Exchange) radio(mode string) bool {
	body, ok := x.response("AT+CFUN?")
	value, _, _ := strings.Cut(strings.TrimSpace(strings.TrimPrefix(body, "+CFUN:")), ",")
	return ok && strings.HasPrefix(body, "+CFUN:") && value == mode
}
