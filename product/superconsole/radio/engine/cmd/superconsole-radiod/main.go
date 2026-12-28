//go:build !operatortool

// superconsole-radiod is the one radio engine binary (design 08 rev 2, B-RAD-04). Every
// supported provider is compiled in; the device profile chooses one at start:
//
//	/etc/superconsole/device.json  {"schema": 1, "provider": "mediatek-t750"}
//
// `superconsole-radiod serve` is the authoritative modem service (ADR-0016): one process,
// one executor for every modem state change, data session (backend named by the profile's
// "connection" field) and radio provider commands alike. `superconsole-radiod session ...`
// and netifd's cellular protocol are clients of its socket.
//
// The arguments and the name the program was run as pass through unchanged, so each
// provider keeps its heritage command-line and rpcd contract (the ZTE adapter is a
// multi-call binary keyed by os.Args[0], and its detached jobs re-execute this binary,
// which reads the same profile). An unknown or unreadable profile refuses to start.
package main

import (
	"encoding/json"
	"fmt"
	"io"
	"os"

	"modemctl/antenna"
	v3 "modemctl/contract/v3"
	"modemctl/lifecycle"
	"modemctl/mc7510/cellular"
	"modemctl/mtkphy"
	"modemctl/providers/sim"
	"modemctl/providers/t750"
	"modemctl/providers/t830"
	"modemctl/providers/zte"
	"modemctl/service"
	"modemctl/session"
	"modemctl/session/qldatacall"
	"modemctl/session/simsession"
	"modemctl/session/t830session"
)

// DefaultProfile is installed by the superconsole-device-<id> package.
const DefaultProfile = "/etc/superconsole/device.json"

// Providers maps profile provider names to entry points.
var Providers = map[string]func(){
	"mediatek-t750": t750.Main,
	t830.Provider:   t830.Main,
	"zte-mc7510":    zte.Main,
	"simulator":     func() { os.Exit(simMain(os.Args[1:], os.Stdout)) },
}

// Connections maps profile connection names to session backends.
var Connections = map[string]func() session.Backend{
	cellular.BackendName: func() session.Backend { return cellular.NewSessionBackend() },
	qldatacall.Name:      func() session.Backend { return qldatacall.New() },
	simsession.Name:      func() session.Backend { return &simsession.Backend{} },
	t830session.Name:     func() session.Backend { return t830session.New() },
}

type profile struct {
	Schema     int               `json:"schema"`
	Provider   string            `json:"provider"`
	Connection string            `json:"connection"`
	Antenna    *antenna.Geometry `json:"antenna"` // only with a motorised antenna
}

func readProfile(path string) (profile, error) {
	var p profile
	raw, err := os.ReadFile(path)
	if err == nil {
		err = json.Unmarshal(raw, &p)
	}
	if err != nil {
		return p, fmt.Errorf("device profile %s: %w", path, err)
	}
	return p, nil
}

func selectProvider(path string) (string, error) {
	raw, err := os.ReadFile(path)
	if err != nil {
		return "", fmt.Errorf("device profile %s: %w", path, err)
	}
	var p profile
	if err := json.Unmarshal(raw, &p); err != nil {
		return "", fmt.Errorf("device profile %s: %w", path, err)
	}
	if p.Schema != 1 {
		return "", fmt.Errorf("device profile %s: schema %d not supported", path, p.Schema)
	}
	if _, ok := Providers[p.Provider]; !ok {
		return "", fmt.Errorf("device profile %s: unknown provider %q", path, p.Provider)
	}
	return p.Provider, nil
}

// simMain serves the simulator provider: status | capabilities | scenarios.
// SUPERCONSOLE_SIM_SCENARIO selects the status scenario.
func simMain(args []string, out io.Writer) int {
	enc := json.NewEncoder(out)
	reply := func(v any) int {
		_ = enc.Encode(map[string]any{"ok": true, "version": v3.Version, "provider": sim.Provider, "value": v})
		return 0
	}
	if len(args) != 1 {
		return 2
	}
	switch args[0] {
	case "status":
		name := os.Getenv("SUPERCONSOLE_SIM_SCENARIO")
		if name == "" {
			name = "lte-ca-b32-sdl-invalid-rf-scheduled"
		}
		s, ok := sim.Scenarios()[name]
		if !ok {
			_ = enc.Encode(map[string]any{"ok": false, "version": v3.Version, "provider": sim.Provider,
				"error": map[string]any{"code": "invalid_argument", "message": "unknown scenario " + name, "retryable": false}})
			return 1
		}
		return reply(s)
	case "capabilities":
		return reply(sim.Capabilities())
	case "scenarios":
		return reply(sim.Names())
	}
	return 2
}

func main() {
	if len(os.Args) == 3 && os.Args[1] == "decode-exploration" && (os.Args[2] == "p35" || os.Args[2] == "t750") {
		if err := mtkphy.DecodeExploration(os.Stdin, os.Stdout, os.Args[2] == "t750"); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		return
	}
	if len(os.Args) == 3 && os.Args[1] == "decode-edmfapp" && (os.Args[2] == "p35" || os.Args[2] == "t750") {
		if err := mtkphy.DecodeSnapshot(os.Stdin, os.Stdout, os.Args[2] == "t750"); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		return
	}
	// Private init/supervisor hook: records state only, never drives the modem.
	if len(os.Args) > 1 && os.Args[1] == "runtime-mark" {
		if len(os.Args) != 5 || os.Geteuid() != 0 {
			fmt.Fprintln(os.Stderr, "runtime-mark requires root and state path, phase, reason")
			os.Exit(2)
		}
		if err := lifecycle.WritePhase(os.Args[2], os.Args[3], os.Args[4]); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		return
	}
	path := DefaultProfile
	if p := os.Getenv("SUPERCONSOLE_DEVICE_PROFILE"); p != "" {
		path = p
	}
	if len(os.Args) > 1 && (os.Args[1] == "serve" || os.Args[1] == "session" || os.Args[1] == "lifecycle" || os.Args[1] == "antenna") && os.Getenv("SUPERCONSOLE_RADIOD_CHILD") == "" {
		os.Exit(serviceMain(path, os.Args[1], os.Args[2:]))
	}
	name, err := selectProvider(path)
	if err != nil {
		fmt.Fprintln(os.Stderr, "superconsole-radiod:", err)
		os.Exit(2)
	}
	Providers[name]()
}

// serviceMain runs the service (serve) or one client call (session ...).
func serviceMain(path, mode string, args []string) int {
	if mode == "lifecycle" {
		if len(args) != 1 || args[0] != "status" {
			fmt.Fprintln(os.Stderr, "usage: superconsole-radiod lifecycle status")
			return 2
		}
		out, err := service.Call(service.Request{Op: "lifecycle.status"})
		if err != nil {
			fmt.Fprintln(os.Stderr, err)
			return 1
		}
		_ = json.NewEncoder(os.Stdout).Encode(out)
		if out["ok"] != true {
			return 1
		}
		return 0
	}
	if mode == "antenna" {
		if len(args) != 1 || (args[0] != "start" && args[0] != "stop" && args[0] != "toggle" && args[0] != "status") {
			fmt.Fprintln(os.Stderr, "usage: superconsole-radiod antenna start|stop|toggle|status")
			return 2
		}
		out, err := service.Call(service.Request{Op: "antenna." + args[0]})
		if err != nil {
			fmt.Fprintln(os.Stderr, err)
			return 1
		}
		_ = json.NewEncoder(os.Stdout).Encode(out)
		if out["ok"] != true {
			return 1
		}
		return 0
	}
	if mode == "session" {
		ops := map[string]string{"capabilities": "session.capabilities", "ready": "session.ready",
			"up": "session.up", "status": "session.status", "down": "session.down"}
		if len(args) < 1 || ops[args[0]] == "" || ((args[0] == "up" || args[0] == "status" || args[0] == "down") != (len(args) == 2)) {
			fmt.Fprintln(os.Stderr, "usage: superconsole-radiod session capabilities|ready|up REQUEST|status ID|down ID")
			return 2
		}
		r := service.Request{Op: ops[args[0]]}
		if len(args) == 2 {
			if args[0] == "up" {
				r.Args = json.RawMessage(args[1])
			} else {
				r.Args, _ = json.Marshal(args[1])
			}
		}
		out, err := service.Call(r)
		if err != nil {
			fmt.Fprintln(os.Stderr, "superconsole-radiod:", err)
			return 1
		}
		_ = json.NewEncoder(os.Stdout).Encode(out)
		if out["ok"] != true {
			return 1
		}
		return 0
	}
	p, err := readProfile(path)
	if err == nil && p.Schema != 1 {
		err = fmt.Errorf("device profile %s: schema %d not supported", path, p.Schema)
	}
	if _, known := Providers[p.Provider]; err == nil && !known {
		err = fmt.Errorf("device profile %s: unknown provider %q", path, p.Provider)
	}
	mk, known := Connections[p.Connection]
	if err == nil && !known {
		err = fmt.Errorf("device profile %s: unknown connection %q", path, p.Connection)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "superconsole-radiod:", err)
		return 2
	}
	exe, _ := os.Executable()
	s := service.New(p.Connection, mk(), service.ChildRadio(exe))
	if p.Antenna != nil {
		s.UseAntenna(*p.Antenna, antenna.OpenMotor)
	}
	if err := s.Serve(); err != nil {
		fmt.Fprintln(os.Stderr, "superconsole-radiod:", err)
		return 1
	}
	return 0
}
