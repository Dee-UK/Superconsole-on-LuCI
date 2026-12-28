//go:build operatortool

// Command mc7510ctl controls a ZTE G5F / MC7510 outdoor 5G CPE over its
// local JSON-RPC interface. See README.md for the full command reference.
package mc7510

import (
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"strconv"
	"strings"
)

func usage() {
	fmt.Fprintf(os.Stderr, `mc7510ctl %s - ZTE G5F/MC7510 controller

Usage:
  mc7510ctl [global options] status
  mc7510ctl [global options] status full
  mc7510ctl [global options] info
  mc7510ctl [global options] tune [--duration SECONDS] [--interval SECONDS]
  mc7510ctl [global options] antenna show
  mc7510ctl [global options] antenna set auto|directional|wide|omni
  mc7510ctl [global options] mode show
  mc7510ctl [global options] mode set auto|5g-lte|sa|lte-3g|lte
  mc7510ctl [global options] bands show
  mc7510ctl [global options] bands capabilities
  mc7510ctl [global options] bands allow [-lte BAND_LIST] [-sa N_BAND_LIST] [-nsa N_BAND_LIST]
  mc7510ctl [global options] bands block [-lte BAND_LIST] [-sa N_BAND_LIST] [-nsa N_BAND_LIST]
  mc7510ctl [global options] bands set [-lte BAND_LIST] [-sa N_BAND_LIST] [-nsa N_BAND_LIST]
  mc7510ctl [global options] cell show
  mc7510ctl [global options] cell lock lte PCI EARFCN
  mc7510ctl [global options] cell lock nr-nsa PCI ARFCN BAND
  mc7510ctl [global options] cell lock nr-sa PCI ARFCN SCS
  mc7510ctl [global options] cell reset
  mc7510ctl [global options] at COMMAND
  mc7510ctl [global options] logs odu [DIRECTORY]
  mc7510ctl [global options] logs modem [SECONDS] [DIRECTORY]
  mc7510ctl [global options] logs tcp [SECONDS] [any|lan|wan_internet] [DIRECTORY]
  mc7510ctl [global options] whitelist help
  mc7510ctl [global options] reboot
  mc7510ctl [global options] login
  mc7510ctl [global options] login --save-password

Global options:
  --router URL       default http://192.168.254.1
  --config FILE      load JSON configuration (default ~/.config/mc7510ctl/config.json if present)
  --timeout SECONDS  HTTP timeout
  --auth             authenticate before the command
  --fresh            ignore the cached session
  --json             emit JSON where supported
  --apply            required only for a non-read-only 'at' command; every
                      other change asks for y/N confirmation instead (--yes
                      to skip it) and is never gated by --apply
  --yes              skip a changing-call confirmation
  --save-password    with 'login': prompt for the password, then save it to
                      the config file so future runs never prompt again

Examples:
  mc7510ctl bands allow -lte B1,B7 -sa N1,N28 -nsa N78
  mc7510ctl bands block -lte B7
  mc7510ctl bands set -lte 1,3,7,8 -nsa 1,28,78 -sa 78

Status, tuning, mode, band, and cell commands work without login on the
tested firmware. 'status full' (which includes neighbour cells), AT, and log
access require login. ODU log download is read-only.

Band, cell-lock, cell-reset, mode, and reboot changes reconnect the ODU;
their confirmation prompt says so (antenna set does not interrupt the
connection, so it's a plain prompt). Every changing command except a
non-read-only 'at' command runs on plain y/N confirmation and does not need
--apply.
`, version)
}

// Main runs the mc7510ctl command line (args excludes the program name)
// using configPath unless --config is given. It returns the exit code.
func Main(args []string, configPath string) int {
	var g Globals
	fs := flag.NewFlagSet("mc7510ctl", flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	fs.StringVar(&g.config, "config", "", "configuration file")
	fs.StringVar(&g.router, "router", "", "router URL")
	fs.IntVar(&g.timeout, "timeout", 0, "timeout seconds")
	fs.BoolVar(&g.forceAuth, "auth", false, "authenticate first")
	fs.BoolVar(&g.fresh, "fresh", false, "ignore cached session")
	fs.BoolVar(&g.jsonOut, "json", false, "JSON output")
	fs.BoolVar(&g.apply, "apply", false, "apply a non-read-only 'at' command")
	fs.BoolVar(&g.yes, "yes", false, "skip confirmation")
	fs.BoolVar(&g.savePassword, "save-password", false, "with 'login': save the entered password to the config file")
	if err := fs.Parse(reorderGlobalFlags(args, map[string]bool{
		"config": true, "router": true, "timeout": true,
		"auth": true, "fresh": true, "json": true, "apply": true, "yes": true, "save-password": true,
		"help": true, "h": true,
	}, map[string]bool{
		"config": true, "router": true, "timeout": true,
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
	if g.timeout > 0 {
		cfg.Timeout = g.timeout
	}
	c := newClient(cfg)
	command := args[0]

	if command == "login" && g.savePassword {
		if err := loginAndSavePassword(c, cfg, g.config); err != nil {
			fail("login: %v", err)
		}
		return 0
	}
	if g.forceAuth || command == "login" {
		if err := authenticate(c, cfg, g.fresh || command == "login"); err != nil {
			fail("login: %v", err)
		}
		if command == "login" {
			fmt.Println("authenticated session cached")
			return 0
		}
	}

	switch command {
	case "at":
		if len(args) < 2 {
			fail("at requires a command")
		}
		runAT(c, cfg, g, strings.Join(args[1:], " "))
	case "logs":
		if len(args) < 2 {
			fail("logs requires odu|modem|tcp")
		}
		switch args[1] {
		case "odu":
			if len(args) > 3 {
				fail("logs odu accepts at most one DIRECTORY")
			}
			directory := ""
			if len(args) == 3 {
				directory = expandHome(args[2])
			}
			downloadODULog(c, cfg, g, directory)
		case "modem":
			if len(args) > 4 {
				fail("logs modem requires [SECONDS] [DIRECTORY]")
			}
			seconds, directory := 30, ""
			if len(args) >= 3 {
				parsed, err := strconv.Atoi(args[2])
				if err != nil {
					fail("logs modem duration must be an integer number of seconds")
				}
				seconds = parsed
			}
			if len(args) == 4 {
				directory = expandHome(args[3])
			}
			captureLog(c, cfg, g, "modem", seconds, "", directory)
		case "tcp":
			if len(args) > 5 {
				fail("logs tcp requires [SECONDS] [any|lan|wan_internet] [DIRECTORY]")
			}
			seconds, iface, directory := 30, "any", ""
			if len(args) >= 3 {
				parsed, err := strconv.Atoi(args[2])
				if err != nil {
					fail("logs tcp duration must be an integer number of seconds")
				}
				seconds = parsed
			}
			if len(args) >= 4 {
				iface = strings.ToLower(args[3])
			}
			if len(args) == 5 {
				directory = expandHome(args[4])
			}
			captureLog(c, cfg, g, "tcp", seconds, iface, directory)
		default:
			fail("logs requires odu|modem|tcp")
		}
	case "antenna":
		runAntennaCommand(c, cfg, g, args)
	case "tune":
		if err := runTune(c, args[1:], g.jsonOut); err != nil {
			fail("tune: %v", err)
		}
	case "info":
		if len(args) != 1 {
			fail("info does not accept arguments")
		}
		runInfo(c, cfg, g)
	case "status", "mode", "bands", "cell":
		if command == "status" && len(args) == 2 && args[1] == "full" {
			snapshot, err := c.snapshot()
			if err != nil {
				fail("read status: %v", err)
			}
			runStatusFull(c, cfg, g, snapshot)
			return 0
		}
		if command == "bands" && len(args) == 2 && args[1] == "capabilities" {
			showModemBandCapabilities(c, cfg, g)
			return 0
		}
		if command == "mode" && len(args) >= 2 && args[1] == "set" {
			runModeSet(c, cfg, g, args)
			return 0
		}
		if command == "bands" && len(args) >= 2 && (args[1] == "allow" || args[1] == "block") {
			runBandsChange(c, cfg, g, args[1] == "allow", args[2:])
			return 0
		}
		if command == "bands" && len(args) >= 2 && args[1] == "set" {
			runBandsSet(c, cfg, g, args[2:])
			return 0
		}
		if command == "cell" && len(args) >= 2 && args[1] == "lock" {
			runCellLock(c, cfg, g, args)
			return 0
		}
		if command == "cell" && len(args) == 2 && args[1] == "reset" {
			runCellReset(c, cfg, g)
			return 0
		}
		validRead := len(args) == 1 && command == "status"
		validRead = validRead || (len(args) == 2 && args[1] == "show" && (command == "mode" || command == "bands" || command == "cell"))
		if !validRead {
			fail("invalid %s command; run mc7510ctl with no arguments for usage", command)
		}
		snapshot, err := c.snapshot()
		if err != nil {
			fail("read status: %v", err)
		}
		if g.jsonOut {
			printJSON(snapshot)
			return 0
		}
		switch command {
		case "status":
			// Quick status remains usable without an authenticated modem session.
			// When EDMFAPP 6,4 is available, add its compact live PHY summary;
			// otherwise preserve the original anonymous status output.
			edmfapp, egreg := readQuickStatusAT(c, cfg, g)
			var carrierReport *carrierReport
			if edmfapp != "" {
				if parsed, err := parseCarrierReport(edmfapp); err == nil {
					carrierReport = &parsed
				}
			}
			printStatusQuick(snapshot, carrierReport, parseEGREGENDC(egreg))
		case "mode":
			fmt.Println(first(snapshot.Network, "net_select"))
		case "bands":
			printBandsShow(c, cfg, g, snapshot.Network)
		case "cell":
			printCells(snapshot.Network)
		}
	case "whitelist":
		runWhitelist(cfg, g, args)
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
