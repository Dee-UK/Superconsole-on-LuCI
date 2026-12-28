package mtkphy

import (
	"errors"
	"regexp"
	"strconv"
	"strings"
)

// WhitelistFieldBytes is the size of the modem's whitelist field.
const WhitelistFieldBytes = 2016

var (
	reATOK       = regexp.MustCompile(`(?m)^OK\s*$`)
	reECACOMB    = regexp.MustCompile(`(?s)\+ECACOMB:\s*"([^"]*)"`)
	reESBPActive = regexp.MustCompile(`(?m)^\+ESBP:\s*0\s*,\s*(\d+)\s*,`)
	reESBPFlag   = regexp.MustCompile(`(?m)^\+ESBP:\s*([01])\s*$`)
	reECASW      = regexp.MustCompile(`(?m)^\+ECASW:\s*([01])\s*$`)
)

func printable(s string) bool {
	for i := 0; i < len(s); i++ {
		if s[i] < 32 || s[i] > 126 {
			return false
		}
	}
	return true
}

// ParseECACOMB decodes the running whitelist from AT+ECACOMB=0,0.
func ParseECACOMB(raw string) ([]string, error) {
	if !reATOK.MatchString(strings.TrimSpace(raw)) || strings.Contains(raw, "ERROR") {
		return nil, errors.New("incomplete or failed ECACOMB response")
	}
	matches := reECACOMB.FindAllStringSubmatch(raw, -1)
	if len(matches) != 1 {
		return nil, errors.New("expected exactly one ECACOMB whitelist")
	}
	field := strings.TrimSpace(matches[0][1])
	if len(field) >= WhitelistFieldBytes || !printable(field) {
		return nil, errors.New("invalid ECACOMB whitelist text")
	}
	if field == "" {
		return []string{}, nil
	}
	out := strings.Split(field, ";")
	for _, combo := range out {
		if strings.TrimSpace(combo) == "" {
			return nil, errors.New("empty ECACOMB combination")
		}
	}
	return out, nil
}

// ParseESBPActive takes the active SIM-0 operator profile from AT+ESBP?.
func ParseESBPActive(raw string) (int, error) {
	m := reESBPActive.FindAllStringSubmatch(strings.ReplaceAll(raw, "\r", ""), -1)
	if len(m) != 1 {
		return 0, errors.New("cannot determine a unique active SIM-0 SBPID")
	}
	return strconv.Atoi(m[0][1])
}

// ParseESBPFlag reads a feature flag from AT+ESBP=7,"NAME".
func ParseESBPFlag(raw string) (bool, error) {
	m := reESBPFlag.FindStringSubmatch(strings.ReplaceAll(raw, "\r", ""))
	if m == nil {
		return false, errors.New("cannot parse the feature flag")
	}
	return m[1] == "1", nil
}

// ParseECASW reads the CA switch from AT+ECASW?.
func ParseECASW(raw string) (bool, error) {
	m := reECASW.FindStringSubmatch(strings.ReplaceAll(raw, "\r", ""))
	if m == nil {
		return false, errors.New("cannot parse ECASW")
	}
	return m[1] == "1", nil
}
