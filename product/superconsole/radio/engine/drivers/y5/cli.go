//go:build operatortool

// Command y5ctl controls a GreenPacket Y5-210MU over its local web API
// (and SSH for raw AT). See README.md for the command reference. The on-device
// console build does not include the CLI (see cli_device.go).
package y5

import (
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"sort"
	"strings"
)

func usage() {
	fmt.Fprintf(os.Stderr, `y5ctl %s - GreenPacket Y5-210MU controller

Usage:
  y5ctl [global options] status
  y5ctl [global options] status full
  y5ctl [global options] info
  y5ctl [global options] tune [--duration SECONDS] [--interval SECONDS]
  y5ctl [global options] mode show
  y5ctl [global options] mode set VALUE
  y5ctl [global options] bands show
  y5ctl [global options] bands allow [-lte BAND_LIST] [-nr N_BAND_LIST] [BAND ...]
  y5ctl [global options] bands block [-lte BAND_LIST] [-nr N_BAND_LIST] [BAND ...]
  y5ctl [global options] bands set [-lte BAND_LIST] [-sa N_BAND_LIST] [-nsa N_BAND_LIST] [-nr N_BAND_LIST]
  y5ctl [global options] cell show
  y5ctl [global options] cell scan
  y5ctl [global options] cell lock lte PCI EARFCN [BAND]
  y5ctl [global options] cell lock nr PCI ARFCN BAND
  y5ctl [global options] cell lock-list lte:EARFCN:PCI [nr:ARFCN:PCI:BAND ...] --apply
  y5ctl [global options] cell lock-list clear --apply
  y5ctl [global options] cell lock-list show
  y5ctl [global options] cell reset
  y5ctl [global options] at COMMAND
  y5ctl [global options] logs syslog [FILE]
  y5ctl [global options] reboot
  y5ctl [global options] login
  y5ctl [global options] login --save-password
  y5ctl [global options] preset list|show NAME
  y5ctl [global options] whitelist expand|size|build|clear-package|validate|deploy|verify|selftest ...
  y5ctl [global options] neighbours [install]
  y5ctl [global options] access [status|setup [--unit NAME] [--sftp] [--lan-ip IP]|add-sftp]
  modemctl gui        (the Modem Control desktop app)

Global options:
  --router URL       default https://192.168.0.1
  --config FILE      load JSON configuration (default ~/.config/y5ctl/config.json if present)
  --username NAME    web login user (default admin)
  --timeout SECONDS  HTTP timeout
  --auth             authenticate before the command
  --fresh            ignore the cached token
  --json             emit JSON where supported
  --apply            required only for a non-read-only 'at' command; every
                      other change asks for y/N confirmation instead (--yes
                      to skip it) and is never gated by --apply
  --yes              skip a changing-call confirmation
  --save-password    with 'login': prompt once, then save to
                      ~/.config/y5ctl/config.json so token refresh is silent

Examples:
  y5ctl bands allow -lte B1,B7 -nr N78
  y5ctl bands block B20
  y5ctl bands set -lte 1,3,7,8 -nsa 1,28,78 -sa 78
  y5ctl cell lock lte 414 2850
  y5ctl cell lock lte 414 2850 B7
  y5ctl cell lock nr 284 641376 N78
  y5ctl at 'AT+CGSN'
  y5ctl login --save-password

Band, cell-lock, cell-reset, mode, and reboot changes reconnect the modem.
'cell reset' clears preferred-cell selection only (bands unchanged).
their confirmation prompt says so. Every changing command except a
non-read-only 'at' command runs on plain y/N confirmation and does not need
--apply. Raw AT commands go over SSH to the ATCI socket on the modem (default Host y5-1).
'status full' also uses SSH for AT+EDMFAPP carrier/RX detail and the
on-modem mipc-neighbours helper (MIPC 0x044b) for neighbour cells.
`, version)
}

// Main runs the y5ctl command line (args excludes the program name) using
// configPath unless --config is given. It returns the exit code.
func Main(args []string, configPath string) int {
	var g Globals
	fs := flag.NewFlagSet("y5ctl", flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	fs.StringVar(&g.config, "config", "", "configuration file")
	fs.StringVar(&g.router, "router", "", "router URL")
	fs.StringVar(&g.username, "username", "", "router username")
	fs.IntVar(&g.timeout, "timeout", 0, "timeout seconds")
	fs.BoolVar(&g.forceAuth, "auth", false, "authenticate first")
	fs.BoolVar(&g.fresh, "fresh", false, "ignore cached token")
	fs.BoolVar(&g.jsonOut, "json", false, "JSON output")
	fs.BoolVar(&g.apply, "apply", false, "apply a non-read-only 'at' command")
	fs.BoolVar(&g.yes, "yes", false, "skip confirmation")
	fs.BoolVar(&g.savePassword, "save-password", false, "with 'login': save the entered password to the config file")
	// macOS may pass -psn_* when an app bundle is launched from Finder.
	var argv []string
	for _, a := range args {
		if !strings.HasPrefix(a, "-psn_") {
			argv = append(argv, a)
		}
	}
	if err := fs.Parse(reorderGlobalFlags(argv, map[string]bool{
		"config": true, "router": true, "username": true, "timeout": true,
		"auth": true, "fresh": true, "json": true, "apply": true, "yes": true, "save-password": true,
		"help": true, "h": true,
	}, map[string]bool{
		"config": true, "router": true, "username": true, "timeout": true,
	})); err != nil {
		usage()
		if errors.Is(err, flag.ErrHelp) {
			return 0
		}
		os.Exit(2)
	}
	args = fs.Args()
	if len(args) == 0 {
		usage()
		return 0
	}
	if args[0] == "help" || args[0] == "--help" {
		usage()
		return 0
	}
	if args[0] == "--version" || args[0] == "-version" || args[0] == "version" {
		fmt.Printf("y5ctl %s\n", version)
		return 0
	}

	if g.config == "" {
		g.config = configPath
	}
	cfg, err := loadConfig(g.config)
	if err != nil {
		fail("load config: %v", err)
	}
	if g.router != "" {
		cfg.Router = g.router
	}
	if g.username != "" {
		cfg.Username = g.username
	}
	if g.timeout > 0 {
		cfg.Timeout = g.timeout
	}

	c := newClient(cfg)
	command := args[0]

	if command == "preset" {
		runPreset(cfg, args)
		return 0
	}

	if command == "login" && g.savePassword {
		if err := loginAndSavePassword(c, cfg, g.config); err != nil {
			fail("login: %v", err)
		}
		return 0
	}

	// Whitelist work is SSH-only; it never needs the web token.
	if command == "whitelist" || command == "wl" {
		runWhitelist(cfg, g, args)
		return 0
	}

	if command == "access" {
		runAccess(cfg, g.config, args)
		return 0
	}

	if command == "neighbours" || command == "neighbors" {
		runNeighbours(cfg, g, args)
		return 0
	}

	// AT uses SSH, not the web token — still allow optional web auth if --auth.
	if command == "at" {
		if len(args) < 2 {
			fail("at requires a command")
		}
		if g.forceAuth {
			if err := ensureAuthenticated(c, cfg, g); err != nil {
				fail("login: %v", err)
			}
		}
		runAT(cfg, g, strings.Join(args[1:], " "))
		return 0
	}

	if g.forceAuth || command == "login" {
		g.fresh = g.fresh || command == "login"
		if err := authenticate(c, cfg, g.fresh || command == "login"); err != nil {
			fail("login: %v", err)
		}
		if command == "login" {
			fmt.Println("authenticated session cached")
			return 0
		}
	} else {
		// Restore cached token when present, then validate.
		if tok := os.Getenv(cfg.TokenEnv); tok != "" {
			c.token = tok
		} else if tok := readToken(cfg.TokenCache, cfg.Router, cfg.Username); tok != "" {
			c.token = tok
		}
		if err := ensureAuthenticated(c, cfg, g); err != nil {
			fail("login: %v", err)
		}
	}

	switch command {
	case "info":
		if len(args) != 1 {
			fail("info does not accept arguments")
		}
		runInfo(c, g)
	case "status":
		full := false
		if len(args) == 2 && args[1] == "full" {
			full = true
		} else if len(args) > 1 {
			fail("status accepts at most 'full'")
		}
		runStatus(c, cfg, g, full)
	case "tune":
		runTune(c, cfg, g, args[1:])
	case "mode":
		runModeCommand(c, cfg, g, args)
	case "bands":
		runBandsCommand(c, cfg, g, args)
	case "cell":
		runCellCommand(c, cfg, g, args)
	case "logs":
		runLogs(c, args)
	case "reboot":
		if len(args) != 1 {
			fail("reboot does not accept arguments")
		}
		runReboot(c, cfg, g)
	default:
		usage()
		os.Exit(2)
	}
	return 0
}

func runPreset(cfg Config, args []string) {
	if len(args) < 2 {
		fail("preset requires list|show")
	}
	switch args[1] {
	case "list":
		var names []string
		for k := range cfg.Presets {
			names = append(names, k)
		}
		sort.Strings(names)
		fmt.Println(strings.Join(names, "\n"))
	case "show":
		if len(args) < 3 {
			fail("preset show requires a name")
		}
		p, ok := cfg.Presets[args[2]]
		if !ok {
			fail("unknown preset %q", args[2])
		}
		for _, m := range []string{"4G", "5G"} {
			fmt.Printf("\n%s\n%s\n", m, strings.Repeat("-", len(m)))
			for _, b := range p[m] {
				fmt.Printf("%-5s Allow\n", b)
			}
		}
	default:
		fail("preset requires list|show")
	}
}
