//go:build operatortool

package mc7510

import (
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"time"

	"modemctl/core"
	"modemctl/mtkca"
)

const wlUsage = `mc7510ctl whitelist - MC7510 CA-combination whitelist (v4 AES-CBC OPOTA)

Usage:
  mc7510ctl whitelist expand   [COMBO ...|--file F] [--minul N] [--maxul N] [--strict-bands] [--json]
  mc7510ctl whitelist size     [COMBO ...|--file F] [--expand] [--minul N] [--maxul N]
  mc7510ctl whitelist build    [COMBO ...|--file F] --output PKG [--expand] [--force] [--target HOST]
  mc7510ctl whitelist clear-package --output PKG [--target HOST]
  mc7510ctl whitelist validate PKG
  mc7510ctl whitelist deploy   PKG [--yes] [--reboot] [--verify] [--no-909] [--disable-909]
                                [--retarget] [--allow-empty] [--backup-dir DIR] [--target HOST]
  mc7510ctl whitelist verify   [--wait SECONDS] [--expect PKG|TEXT] [--target HOST]
  mc7510ctl whitelist selftest [--target HOST]

Combos read from arguments (';'-joined readbacks accepted), --file, or stdin.
Component grammar: <band><DL>[<UL>], classes A-F, e.g. 7A, 40C, 7CA.
build/clear-package/deploy/verify/selftest need SSH to the modem (--target,
use the configured ssh_host). deploy is a DRY-RUN unless --yes.
Backups default to ~/Documents/Modem Control/mc7510/backups/.
`

type wlFlags struct {
	file, output, target, backupDir, expect                      string
	minul, maxul, wait                                           int
	strict, json, expand, force                                  bool
	yes, reboot, verify, no909, retarget, allowEmpty, disable909 bool
}

func runWhitelist(cfg Config, g Globals, args []string) {
	if len(args) < 2 || args[1] == "help" || args[1] == "-h" || args[1] == "--help" {
		fmt.Fprint(os.Stderr, wlUsage)
		if len(args) < 2 {
			os.Exit(2)
		}
		return
	}
	sub := args[1]
	var f wlFlags
	fs := flag.NewFlagSet("whitelist "+sub, flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	fs.StringVar(&f.file, "file", "", "")
	fs.StringVar(&f.output, "output", "", "")
	fs.StringVar(&f.target, "target", "", "")
	fs.StringVar(&f.target, "host", "", "")
	fs.StringVar(&f.backupDir, "backup-dir", "", "")
	fs.StringVar(&f.expect, "expect", "", "")
	fs.IntVar(&f.minul, "minul", 1, "")
	fs.IntVar(&f.maxul, "maxul", 2, "")
	fs.IntVar(&f.wait, "wait", 0, "")
	for name, p := range map[string]*bool{
		"strict-bands": &f.strict, "json": &f.json, "expand": &f.expand, "force": &f.force,
		"yes": &f.yes, "reboot": &f.reboot, "verify": &f.verify, "no-909": &f.no909,
		"retarget": &f.retarget, "allow-empty": &f.allowEmpty, "disable-909": &f.disable909,
	} {
		fs.BoolVar(p, name, false, "")
	}
	pos, err := core.ParseInterspersed(fs, args[2:])
	if err != nil {
		fail("whitelist %s: %v", sub, err)
	}
	// --yes / --json may have been consumed as global flags.
	f.yes = f.yes || g.yes
	f.json = f.json || g.jsonOut
	if f.target != "" {
		cfg.SSHHost = f.target
	}
	if err := runWhitelistSub(cfg, sub, f, pos); err != nil {
		fail("%v", err)
	}
}

func runWhitelistSub(cfg Config, sub string, f wlFlags, pos []string) error {
	needInputs := func() ([]string, error) {
		combos, err := mtkca.ReadComboInputs(pos, f.file)
		if err != nil {
			return nil, err
		}
		if f.expand || sub == "expand" {
			return expandList(combos, f.maxul, f.minul)
		}
		return combos, nil
	}
	switch sub {
	case "expand":
		combos, err := needInputs()
		if err != nil {
			return err
		}
		s, warns, err := checkWhitelist(combos, f.strict)
		if err != nil {
			return err
		}
		for _, w := range warns {
			fmt.Fprintf(os.Stderr, "# warning: %s\n", w)
		}
		rep := wlSizeReport(combos)
		if f.json {
			printJSON(map[string]any{"count": len(combos), "size": rep, "combinations": combos})
			return nil
		}
		fmt.Println(s)
		fmt.Fprintf(os.Stderr, "# %d combos, %d/%d bytes (%.1f%% of NVRAM array), %d free\n",
			rep.Combos, rep.UsedBytes, rep.LimitBytes, rep.PctUsed, rep.FreeBytes)
	case "size":
		combos, err := needInputs()
		if err != nil {
			return err
		}
		if _, warns, err := checkWhitelist(combos, false); err != nil {
			// report the size verdict even if over-limit (that IS the point here)
			if !strings.Contains(err.Error(), "over the") {
				return err
			}
		} else {
			for _, w := range warns {
				fmt.Fprintf(os.Stderr, "# warning: %s\n", w)
			}
		}
		printJSON(wlSizeReport(combos))
	case "build":
		if f.output == "" {
			return errors.New("build requires --output")
		}
		combos, err := needInputs()
		if err != nil {
			return err
		}
		value, warnings, err := checkWhitelist(combos, f.strict)
		if err != nil {
			return err
		}
		sbpid, header, err := pullHeader(cfg)
		if err != nil {
			return err
		}
		blob, err := buildPackage(value, header, sbpid)
		if err != nil {
			return err
		}
		info, err := validatePackage(blob)
		if err != nil {
			return err
		}
		if err := core.WriteNew(f.output, blob, f.force); err != nil {
			return err
		}
		info.Output, info.Warnings = f.output, &warnings
		printJSON(info)
	case "clear-package":
		if f.output == "" {
			return errors.New("clear-package requires --output")
		}
		sbpid, header, err := pullHeader(cfg)
		if err != nil {
			return err
		}
		blob, err := buildClearPackage(header, sbpid)
		if err != nil {
			return err
		}
		info, err := validatePackage(blob)
		if err != nil {
			return err
		}
		if err := core.WriteNew(f.output, blob, false); err != nil {
			return err
		}
		info.Output = f.output
		printJSON(info)
	case "validate":
		if len(pos) != 1 {
			return errors.New("validate requires one package path")
		}
		b, err := os.ReadFile(pos[0])
		if err != nil {
			return err
		}
		info, err := validatePackage(b)
		if err != nil {
			return err
		}
		printJSON(info)
	case "deploy":
		if len(pos) != 1 {
			return errors.New("deploy requires one package path")
		}
		b, err := os.ReadFile(pos[0])
		if err != nil {
			return err
		}
		_, err = wlDeploy(cfg, b, DeployOptions{
			Yes: f.yes, Reboot: f.reboot, Verify: f.verify, No909: f.no909, Retarget: f.retarget,
			AllowEmpty: f.allowEmpty, Disable909: f.disable909, BackupDir: f.backupDir,
		}, func(r DeployReport) { printJSON(r) })
		return err
	case "verify":
		if f.wait > 0 && !waitOnline(cfg, time.Duration(f.wait)*time.Second) {
			return errors.New("modem not ready before timeout")
		}
		st, err := liveState(cfg)
		if err != nil {
			return err
		}
		matches := true
		if f.expect != "" {
			var combos []string
			if strings.EqualFold(filepath.Ext(f.expect), ".mcfopota") {
				b, err := os.ReadFile(f.expect)
				if err != nil {
					return err
				}
				info, err := validatePackage(b)
				if err != nil {
					return err
				}
				if info.SBPID == nil || *info.SBPID != st.ActiveSBPID {
					return errors.New("expected package targets a different operator profile")
				}
				combos = info.Combinations
			} else {
				b, err := os.ReadFile(f.expect)
				if err != nil {
					return err
				}
				combos = []string{}
				for _, x := range strings.Split(strings.ReplaceAll(string(b), ";", "\n"), "\n") {
					if x = strings.TrimSpace(x); x != "" {
						combos = append(combos, x)
					}
				}
			}
			matches = equalStrings(combos, st.Combos)
			st.MatchesExpected = &matches
		}
		finishVerify(&st, matches)
		printJSON(st)
		if !strings.HasPrefix(st.Result, "APPLIED") && st.Result != "CLEARED" {
			os.Exit(2)
		}
	case "selftest":
		sbpid, err := wlSelftest(cfg)
		if err != nil {
			return err
		}
		printJSON(map[string]any{"result": "PASS", "active_sbpid": sbpid})
	default:
		return fmt.Errorf("unknown whitelist command %q (see: mc7510ctl whitelist help)", sub)
	}
	return nil
}

// finishVerify sets Result: APPLIED / CLEARED / NOT-APPLIED (package on disk
// for this profile but not running), EMPTY-ENABLED (stock settings, no list,
// feature 909 on), or NOT-VERIFIED.
func finishVerify(st *LiveState, matches bool) {
	switch {
	case (st.Applied || st.Cleared) && matches:
		if st.Cleared {
			st.Result = "CLEARED"
		} else {
			st.Result = "APPLIED"
		}
	case st.PackageKind == "stock-settings" && st.RunningCombos == 0 && st.Feature909 == "on":
		st.Result = "EMPTY-ENABLED"
	case st.PackageSBPID != nil && *st.PackageSBPID == st.ActiveSBPID && st.OndiskPackageCombos > 0 && st.RunningCombos == 0:
		st.Result = "NOT-APPLIED"
	default:
		st.Result = "NOT-VERIFIED"
	}
}
