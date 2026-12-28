package cellular

import (
	"strings"
	"time"
)

// Connection returns a read-only projection of the selected profile and live WAN.
// Profile credentials and WAN addresses are deliberately outside this projection.
func (d Device) Connection() (map[string]any, error) {
	status, sessionErr := d.session()
	selection, row, profileErr := d.selectedProfile()
	if sessionErr != nil && profileErr != nil {
		return nil, sessionErr
	}
	value := map[string]any{"observed_at": time.Now().Unix(), "source": "mc7510-stock"}
	savedProtocol := text(row["pdpType"])
	if profileErr == nil {
		value["automatic_apn"] = strings.HasPrefix(selection, "auto/")
		if saved, _ := row["wanapn"].(string); saved != "" && apnPattern.MatchString(saved) {
			value["saved_apn"] = saved
		}
		if auth := map[string]string{"0": "None", "1": "PAP", "2": "CHAP", "3": "PAP or CHAP"}[text(row["pppAuthMode"])]; auth != "" {
			value["authentication"] = auth
		}
		if configured := map[string]string{"1": "IPv4", "2": "IPv6", "3": "IPv4 + IPv6"}[savedProtocol]; configured != "" {
			value["configured_protocol"] = configured
		}
	}

	liveProtocol := map[string]string{
		"ipv4_connected":      "IPv4",
		"ipv6_connected":      "IPv6",
		"ipv4_ipv6_connected": "IPv4 + IPv6",
	}[text(status["connect_status"])]
	if liveProtocol == "" {
		return value, nil
	}
	value["protocol"] = liveProtocol
	saved, _ := value["saved_apn"].(string)
	if saved == "" || !protocol(savedProtocol) {
		return value, nil
	}
	// The stock WAN CID is its own index. Match the active AT context to the
	// selected profile through the modem's context definitions and live APN.
	definitions, err := d.M.Read("AT+CGDCONT?")
	if err != nil {
		return value, nil
	}
	active, err := d.M.Read("AT+CGCONTRDP")
	if err == nil {
		expected := Profile{APN: saved, IPType: savedProtocol}
		if apn, unique := matchingActiveContext(definitions, active, expected); unique && apn != "" && apnPattern.MatchString(apn) {
			value["network_apn"] = apn
		}
	}
	return value, nil
}
