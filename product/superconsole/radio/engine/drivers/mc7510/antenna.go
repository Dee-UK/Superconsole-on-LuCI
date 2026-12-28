//go:build operatortool

package mc7510

import (
	"errors"
	"fmt"
	"strconv"
	"strings"
	"time"
)

func displayRXValue(value *int, unit string) string {
	if value == nil {
		return "-"
	}
	return strconv.Itoa(*value) + unit
}

var antennaModeToRouter = map[string]string{
	"auto":             "auto",
	"automatic":        "auto",
	"directional":      "front_directional",
	"wide":             "rear_directional",
	"wide-directional": "rear_directional",
	"omni":             "omni",
	"omnidirectional":  "omni",
}

var antennaModeFromRouter = map[string]string{
	"auto":              "auto",
	"front_directional": "directional",
	"rear_directional":  "wide",
	"omni":              "omni",
}

func parseAntennaMode(raw string) (string, string, error) {
	name := strings.ToLower(strings.TrimSpace(raw))
	if routerMode, ok := antennaModeToRouter[name]; ok {
		return antennaModeName(routerMode), routerMode, nil
	}
	if friendly, ok := antennaModeFromRouter[name]; ok {
		return friendly, name, nil
	}
	return "", "", fmt.Errorf("unknown antenna mode %q; use auto|directional|wide|omni", raw)
}

func antennaModeName(routerMode string) string {
	if friendly, ok := antennaModeFromRouter[strings.ToLower(strings.TrimSpace(routerMode))]; ok {
		return friendly
	}
	return strings.TrimSpace(routerMode)
}

func readAntennaMode(c *Client, cfg Config, g Globals) (string, map[string]any, error) {
	result, err := callDeveloperProtected(c, cfg, g, callSpec{"uci", "get", map[string]any{"config": "zte_nwinfo", "section": "odu_as_mode"}})
	if err != nil {
		return "", nil, err
	}
	values, _ := result["values"].(map[string]any)
	if values == nil {
		return "", result, errors.New("router returned no antenna-mode values")
	}
	mode := first(values, "odu_as_mode", "mode", "as_mode")
	if mode == "" {
		return "", result, errors.New("router returned no antenna-mode value")
	}
	return mode, result, nil
}

func verifyAntennaMode(c *Client, cfg Config, g Globals, expected string) error {
	_, err := pollUntilRetained(8, 500*time.Millisecond, expected, func() (string, error) {
		mode, _, err := readAntennaMode(c, cfg, g)
		return mode, err
	})
	return err
}

// runAntennaCommand handles `antenna show` and `antenna set`. Antenna
// receive-path statistics moved to `status full` (see carriers.go/antenna
// report types above), so this no longer has a `stats` subcommand.
func runAntennaCommand(c *Client, cfg Config, g Globals, args []string) {
	if len(args) == 2 && args[1] == "show" {
		mode, raw, err := readAntennaMode(c, cfg, g)
		if err != nil {
			fail("read antenna mode: %v", err)
		}
		if g.jsonOut {
			printJSON(map[string]any{"mode": antennaModeName(mode), "router_value": mode, "raw": raw})
		} else {
			fmt.Printf("%-18s %s\n", "Antenna mode", antennaModeName(mode))
			fmt.Printf("%-18s %s\n", "Router value", mode)
			if values, ok := raw["values"].(map[string]any); ok && first(values, "auto_ant_state") != "" {
				fmt.Printf("%-18s %s\n", "Auto-mode samples", first(values, "auto_ant_state"))
			}
		}
		return
	}
	if len(args) == 3 && args[1] == "set" {
		friendly, routerMode, err := parseAntennaMode(args[2])
		if err != nil {
			fail("antenna set: %v", err)
		}
		if confirmAndRun(c, cfg, g, callSpec{"zte_nwinfo_api", "nwinfo_set_odu_as_mode", map[string]any{"odu_as_mode": routerMode}}, "Set antenna mode to "+friendly, false) {
			if err := verifyAntennaMode(c, cfg, g, routerMode); err != nil {
				fail("antenna mode change was not retained: %v", err)
			}
			fmt.Println("Verified antenna mode:", friendly)
		}
		return
	}
	fail("antenna requires show or set auto|directional|wide|omni")
}
