//go:build operatortool

package mc7510

import (
	"fmt"
	"modemctl/core"
	"strings"
	"time"
)

// Read the existing ATCID socket using the router's Lua/nixio runtime. No
// helper installation or modem setting changes; only these diagnostic reads.
func detailATOverSSH(cfg Config, command string) (string, error) {
	if !isDiagnosticRead(command) {
		return "", fmt.Errorf("unsupported diagnostic read")
	}
	return sshAT(cfg, command)
}

func sshAT(cfg Config, command string) (string, error) {
	script, err := core.ATCIScript(command)
	if err != nil {
		return "", err
	}
	raw, err := sshExec(cfg, "lua -", []byte(script), core.ATResponseTimeout(command)+10*time.Second, true)
	if err != nil {
		return "", err
	}
	text := strings.TrimSpace(string(raw))
	if !reATOK.MatchString(text) && !strings.Contains(text, "ERROR") {
		return "", fmt.Errorf("%s: failed or incomplete AT response", command)
	}
	return text, nil
}

func isDiagnosticRead(command string) bool {
	switch command {
	case "AT+ECACOMB=0,0", "ATI", "AT+EDMFAPP=6,4", "AT+EDMFAPP=6,9", "AT+EDMFAPP=6,10", "AT+EPBSE?", "AT+EPBSE=?", "AT+EPBSEH?", "AT+EPBSEH=?", "AT+EGREG?":
		return true
	}
	return false
}

// Auto selects one route for writes: it never retries a timed-out write on
// another transport. Diagnostic reads may fall back safely.
func executeAT(c *Client, cfg Config, g Globals, command, transport string, readOnly bool) (string, string, error) {
	if _, err := core.ATCIScript(command); err != nil {
		return "", "", err
	}
	if transport != "auto" && transport != "ssh" && transport != "web" {
		return "", "", fmt.Errorf("unknown AT transport")
	}
	if transport == "ssh" || (transport == "auto" && cfg.SSHHost != "") {
		raw, err := sshAT(cfg, command)
		if err == nil || !readOnly || transport == "ssh" {
			return raw, "ssh", err
		}
	}
	obj, err := callProtected(c, cfg, g, callSpec{Object: "zwrt_zte_mdm.api", Method: "run_at_process", Args: map[string]any{"cmd": command}}, 0)
	if err != nil {
		return "", "web", err
	}
	raw := value(obj, "at_cmd_result")
	if raw == "" {
		return "", "web", fmt.Errorf("empty AT response")
	}
	return strings.TrimSpace(raw), "web", nil
}
func (d *driver) readDetailTransport(command, transport string) (string, string, error) {
	return executeAT(d.client, d.cfg, d.g, command, transport, true)
}
