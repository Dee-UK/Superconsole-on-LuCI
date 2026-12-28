package main

import (
	_ "embed"
	"errors"
	"flag"
	"fmt"
	"os"
	"strings"
	"time"

	"golang.org/x/crypto/ssh"
	"superconsole/installer/internal/owner"
	"superconsole/installer/internal/y5"
	"superconsole/installer/internal/zte"
)

const kitVersion = "0.5.2"

//go:embed detect.sh
var probe string

//go:embed er701.sh
var er701Inventory string

const currentBoot = `set -ef
slot=unknown
for w in $(cat /proc/cmdline); do
    case "$w" in bootslot=a|bootslot=b) slot=${w#bootslot=} ;; esac
done
printf 'Running slot %s, kernel %s\n' "$slot" "$(uname -r)"
`

type options struct {
	host, port, user, key, fp, bhost, mode, directory string
	check, keepB                                      bool
	ahost                                             string
}

func verifyAll() error {
	if _, err := payload(); err != nil {
		return err
	}
	if digest(radioHelper) != helperDigest {
		return errors.New("damaged radio helper")
	}
	if err := owner.Verify("wired"); err != nil {
		return err
	}
	if err := owner.Verify("e5"); err != nil {
		return err
	}
	fmt.Println("E5-250MA signed boot and return adapter verified.")
	if err := y5.Verify(); err != nil {
		return err
	}
	fmt.Println("Y5-210MU stock IPK and boot verified.")
	if err := zte.Verify(); err != nil {
		return err
	}
	fmt.Println("MC7510 scripts, system and release metadata verified.")
	return nil
}

func identify(run runFunc, opts options) (string, error) {
	model, err := run("sh -s", strings.NewReader(probe))
	if err != nil {
		return "", err
	}
	if opts.directory != "" && opts.mode != "finish" && (opts.mode != "install" || (model != "E5-250MA" && model != "Y5-210MU")) {
		return "", errors.New("--runtime-dir is only for E5 or Y5 installation checks and installs")
	}
	if opts.keepB && (model != "E5-250MA" || opts.mode == "app" || opts.bhost != "") {
		return "", errors.New("--e5-keep-stock requires an E5 and cannot be combined with stock preparation or app")
	}
	switch model {
	case "ER701":
		if opts.bhost != "" || !(opts.mode == "status" || (opts.check && opts.mode == "install")) {
			return "", errors.New("ER701 prototype supports --check and --status only")
		}
	case "E5-250MA":
	case "Y5-210MU", "MC7510", "MC7510-OpenWrt":
		if opts.mode == "app" || opts.bhost != "" {
			return "", errors.New("stock app tunnel and B address are E5 options only")
		}
		if strings.HasPrefix(model, "MC7510") && opts.mode != "install" {
			return "", errors.New("use --check on MC7510. Use its Reboot page to switch slots")
		}
	default:
		return "", errors.New("unsupported or conflicting model response")
	}
	return model, nil
}

func execute(in *input, opt options) error {
	var err error
	if opt.host == "" {
		opt.host, err = in.line("Router address: ")
		if err != nil || opt.host == "" {
			return errors.New("address required")
		}
	}
	var pin ssh.PublicKey
	client, err := signIn(in, &pin, opt.host, opt.port, opt.user, opt.key, opt.fp, opt.keepB)
	if err != nil {
		return err
	}
	defer client.Close()
	go func() {
		tick := time.NewTicker(20 * time.Second)
		defer tick.Stop()
		for range tick.C {
			if _, _, e := client.SendRequest("keepalive@openssh.com", true, nil); e != nil {
				return
			}
		}
	}()
	run := remote(client)
	model, err := identify(run, opt)
	if err != nil {
		return err
	}
	if model == "ER701" {
		out, e := run("sh -s", strings.NewReader(er701Inventory))
		if out != "" {
			fmt.Println(out)
		}
		return e
	}
	fmt.Println("Detected", model, "— checking firmware and boot layout")
	if opt.check || model == "MC7510-OpenWrt" {
		out, e := run("sh -s", strings.NewReader(currentBoot))
		if e != nil {
			return e
		}
		fmt.Println(out)
	}
	switch model {
	case "MC7510-OpenWrt":
		return errors.New("MC7510 is running OpenWrt. Installation requires the stock ZTE side")
	case "MC7510":
		return zte.Run(client, pin, opt.host, opt.port, opt.user, opt.key, in.line, in.secret, opt.check)
	case "Y5-210MU":
		return y5.Run(run, in.line, in.secret, opt.mode, opt.check, opt.directory)
	case "E5-250MA":
		files, err := payload()
		if err != nil {
			return err
		}
		if opt.keepB && opt.mode != "status" {
			return runWired(run, in, opt, files[0])
		}
		if opt.bhost == "" {
			opt.bhost = opt.host
		}
		return runE5(client, in, opt.mode, opt.check, files, opt.bhost, opt.directory)
	}
	return errors.New("unsupported model")
}

func main() {
	var opt options
	flag.StringVar(&opt.host, "host", "", "router address")
	flag.StringVar(&opt.port, "port", "22", "current SSH port")
	flag.StringVar(&opt.user, "user", "root", "SSH user with UID 0")
	flag.StringVar(&opt.key, "key", "", "SSH private key path")
	flag.StringVar(&opt.fp, "fingerprint", "", "trusted SHA256 SSH fingerprint")
	flag.StringVar(&opt.directory, "runtime-dir", "", "optional directory of matching owner files for E5 or Y5")
	flag.BoolVar(&opt.keepB, "e5-keep-stock", false, "E5 only: install on A from stock B, preserving B and its SSH access")
	flag.StringVar(&opt.ahost, "openwrt-host", "192.168.1.1", "E5 OpenWrt LAN address for first boot")
	flag.StringVar(&opt.bhost, "stock-b-host", "", "E5 stock B address after handoff (default is --host)")
	flag.BoolVar(&opt.check, "check", false, "run preflight without installing or switching")
	inputs := flag.String("inputs", "", "offline required files for e5 or y5, optionally check --runtime-dir")
	verify := flag.Bool("verify", false, "verify all embedded payloads offline")
	ver := flag.Bool("version", false, "print installer version")
	finish := flag.Bool("finish-e5", false, "resume the A-only E5 installation from OpenWrt A")
	change := flag.Bool("switch", false, "switch confirmed systems on E5 or Y5")
	status := flag.Bool("status", false, "show E5 or Y5 slot status or ER701 inventory")
	app := flag.Bool("stock-app", false, "open stock E5 SuperConsole through SSH")
	flag.Parse()
	if *finish {
		opt.keepB = true
	}
	fmt.Println("SuperConsole Installer", kitVersion, "— E5-250MA | Y5-210MU | MC7510 | ER701 (read only) — private test")
	if *ver {
		return
	}
	in := newInput()
	err := func() error {
		if flag.NArg() != 0 {
			return errors.New("unexpected argument, see --help")
		}
		if *inputs != "" {
			if opt.keepB || *verify || *change || *status || *app || opt.check {
				return errors.New("--inputs is a separate offline operation")
			}
			return owner.Inventory(strings.ToLower(*inputs), opt.directory)
		}
		if *verify {
			if opt.directory != "" {
				return errors.New("use --inputs e5 or --inputs y5 with --runtime-dir")
			}
			return verifyAll()
		}
		opt.mode = "install"
		for name, selected := range map[string]bool{"finish": *finish, "switch": *change, "status": *status, "app": *app} {
			if selected {
				if opt.mode != "install" {
					return errors.New("choose one action")
				}
				opt.mode = name
			}
		}
		return execute(in, opt)
	}()
	if err != nil {
		fmt.Fprintln(os.Stderr, "Stopped.", strings.TrimPrefix(err.Error(), "Stopped. "))
	}
	if in.terminal && len(os.Args) == 1 {
		in.line("Press Enter to close.")
	}
	if err != nil {
		os.Exit(1)
	}
}
