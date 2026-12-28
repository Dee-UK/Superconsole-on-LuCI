//go:build operatortool

package mc7510

import (
	"fmt"
	"modemctl/core"
	"strconv"
	"strings"
)

// readATBatch reads diagnostic commands in order. The web bridge is tried
// first; an unavailable bridge can fall back to explicitly allowed SSH reads.
func readATBatch(c *Client, cfg Config, g Globals, commands ...string) ([]string, error) {
	out := make([]string, 0, len(commands))
	for _, command := range commands {
		raw, _, err := executeAT(c, cfg, g, command, "auto", true)
		if err != nil {
			return nil, err
		}
		out = append(out, raw)
	}
	return out, nil
}

func readATWebBatch(c *Client, cfg Config, g Globals, commands ...string) ([]string, error) {
	results := make([]string, 0, len(commands))
	// The modem owns one AT channel. Avoid asking the RPC server to dispatch
	// concurrent AT calls from a JSON-RPC batch.
	for _, command := range commands {
		raw, _, err := executeAT(c, cfg, g, command, "web", true)
		if err != nil {
			return nil, fmt.Errorf("run_at_process %s: %w", command, err)
		}
		if raw == "" {
			return nil, fmt.Errorf("AT command %q: modem returned no at_cmd_result", command)
		}
		results = append(results, raw)
	}
	return results, nil
}

func isReadOnlyAT(command string) bool {
	command = strings.ToUpper(strings.TrimSpace(command))
	return isDiagnosticRead(command) || command == "AT+CLAC" || core.IsSingleATQuery(command)
}

// runAT is the only place --apply still gates a command: raw, non-read-only
// AT commands can carry arbitrary modem-level side effects the CLI has no
// way to vet in advance, so they stay previewed unless --apply is given (see
// runChangingGated). Every other changing command uses a plain
// y/N confirmation instead -- see confirmAndRun.
func runAT(c *Client, cfg Config, g Globals, command string) {
	command = strings.TrimSpace(command)
	if command == "" {
		fail("at requires a command")
	}
	spec := callSpec{
		Object: "zwrt_zte_mdm.api",
		Method: "run_at_process",
		Args:   map[string]any{"cmd": command},
	}
	if !isReadOnlyAT(command) {
		runChangingGated(c, cfg, g, spec, "Send modem AT command "+strconv.Quote(command))
		return
	}
	raw, _, err := executeAT(c, cfg, g, command, "auto", true)
	if err != nil {
		fail("AT command: %v", err)
	}
	printJSON(map[string]any{"at_cmd_result": raw})
}
