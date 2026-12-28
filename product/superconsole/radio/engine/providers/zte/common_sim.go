package zte

import (
	"errors"
	"strings"

	"modemctl/contract"
	"modemctl/mc7510/modem"
)

func commonSIM(m modem.Modem) contract.Reply {
	status, err := modem.ReadSIMLock(m)
	if errors.Is(err, modem.ErrSIMLockNotReported) {
		return failure("backend_unavailable", "The SIM lock state was not reported.")
	}
	if err != nil {
		return failure("backend_unavailable", "The SIM lock state is unavailable.")
	}
	value := map[string]string{"status": status}
	if status == "READY" {
		readSIMIdentifiers(m, value)
	}
	return ok(value)
}

func readSIMIdentifiers(m modem.Modem, value map[string]string) {
	const object = "zwrt_zte_mdm.api"
	info, err := m.Call(object, "get_sim_info", "{}")
	if err != nil {
		return
	}
	iccid, _ := info["sim_iccid"].(string)
	iccid = strings.TrimSpace(iccid)
	// P35 may include the trailing BCD filler in the stock ICCID string.
	if len(iccid) == 20 && (iccid[19] == 'F' || iccid[19] == 'f') {
		iccid = iccid[:19]
	}
	if masked := maskedSIMID(iccid, 19, 20); masked != "" {
		value["iccid"] = masked
	}

	imsi, _ := info["sim_imsi"].(string)
	masked := maskedSIMID(strings.TrimSpace(imsi), 14, 15)
	if masked == "" {
		// P35's stock SIM response may encode the IMSI for its web UI. Use one
		// fixed read through the stock bridge. Keep it off the public AT allowlist.
		if result, err := m.Call(object, "run_at_process", `{"cmd":"AT+CIMI"}`); err == nil {
			raw, _ := result["at_cmd_result"].(string)
			masked = maskedCIMI(raw)
		}
	}
	if masked != "" {
		value["imsi"] = masked
	}
}

func maskedSIMID(s string, min, max int) string {
	if len(s) < min || len(s) > max || strings.Trim(s, "0123456789") != "" {
		return ""
	}
	return "•••• " + s[len(s)-4:]
}

func maskedCIMI(raw string) string {
	var lines []string
	for line := range strings.SplitSeq(raw, "\n") {
		line = strings.TrimSpace(line)
		if line != "" && line != "AT+CIMI" {
			lines = append(lines, line)
		}
	}
	if len(lines) != 2 || lines[1] != "OK" {
		return ""
	}
	return maskedSIMID(lines[0], 14, 15)
}
