package y5

// Y5-specific GUI endpoints (served under /api/x/): CA whitelist and
// "Add modem access".

import (
	"errors"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"time"

	"modemctl/core"
)

func (d *driver) Routes(mux *http.ServeMux, api func(path string, h func(r *http.Request) (any, error))) {
	api("/api/x/network-scan", d.apiNetworkScan)
	api("/api/x/network-scan/start", d.apiNetworkScanStart)
	api("/api/x/network-scan/stop", d.apiNetworkScanStop)
	api("/api/x/cell-lock/apply", d.apiCellLockApply)
	api("/api/x/cell-lock/state", d.apiCellLockState)
	api("/api/x/reveal", d.apiReveal)
	api("/api/x/wl/expand", d.apiWLExpand)
	api("/api/x/wl/state", d.apiWLState)
	api("/api/x/wl/enabled", d.apiWLEnabled)
	api("/api/x/wl/packages", d.apiWLPackages)
	api("/api/x/wl/build", d.apiWLBuild)
	api("/api/x/wl/clear-package", d.apiWLClearPackage)
	api("/api/x/wl/import", d.apiWLImport)
	api("/api/x/wl/deploy", d.apiWLDeploy)
	api("/api/x/wl/reboot-verify", d.apiWLRebootVerify)
	api("/api/x/wl/selftest", func(r *http.Request) (any, error) {
		if err := core.RequirePOST(r); err != nil {
			return nil, err
		}
		sbpid, err := wlSelftest(d.conf())
		if err != nil {
			return nil, err
		}
		return map[string]any{"result": "PASS", "active_sbpid": sbpid, "operator": operatorName(sbpid)}, nil
	})
	api("/api/x/access/webadmin", d.apiWebAdmin)
	// The SSH-bootstrap "Add modem access" endpoints are desktop-only; the
	// on-device build registers nothing here (see routes_access*.go).
	d.registerAccessRoutes(api)
}

func (d *driver) apiReveal(r *http.Request) (any, error) {
	var req struct {
		Path string `json:"path"`
	}
	if err := core.DecodeBody(r, &req); err != nil {
		return nil, err
	}
	p := req.Path
	if p == "" {
		p = dataDir()
		_ = os.MkdirAll(p, 0o755)
	}
	abs, err := insideDataDir(p)
	if err != nil {
		return nil, err
	}
	return map[string]any{"ok": true}, d.host.Reveal(abs)
}

// ---------------------------------------------------------------- whitelist

func packagesDir() string { return filepath.Join(dataDir(), "packages") }

type wlEditorReq struct {
	Text   string `json:"text"`
	Expand bool   `json:"expand"`
	MinUL  int    `json:"minul"`
	MaxUL  int    `json:"maxul"`
	Strict bool   `json:"strict"`
	Name   string `json:"name"`
}

func (q wlEditorReq) combos() ([]string, error) {
	in := parseComboText(q.Text)
	if q.Expand {
		return expandList(in, q.MaxUL, q.MinUL)
	}
	return in, nil
}

func (d *driver) apiWLExpand(r *http.Request) (any, error) {
	var req wlEditorReq
	if err := core.DecodeBody(r, &req); err != nil {
		return nil, err
	}
	out := map[string]any{"combos": []string{}, "warnings": []string{}, "error": ""}
	combos, err := req.combos()
	if err != nil {
		out["error"] = err.Error()
		out["size"] = wlSizeReport(nil)
		return out, nil
	}
	out["combos"], out["size"] = combos, wlSizeReport(combos)
	if _, warns, err := checkWhitelist(combos, req.Strict); err != nil {
		out["error"] = err.Error()
	} else {
		out["warnings"] = warns
	}
	return out, nil
}

var reCOPS = regexp.MustCompile(`\+COPS:\s*\d+\s*,\s*\d+\s*,\s*"([^"]*)"`)

func (d *driver) apiWLState(r *http.Request) (any, error) {
	cfg := d.conf()
	st, err := liveState(cfg)
	if err != nil {
		return nil, err
	}
	finishVerify(&st, true)
	out := map[string]any{"state": st, "operator": operatorName(st.ActiveSBPID)}
	if cops, err := wlAT(cfg, "AT+COPS?"); err == nil {
		if m := reCOPS.FindStringSubmatch(cops); m != nil {
			out["network"] = m[1]
		}
	}
	return out, nil
}

type wlPackageEntry struct {
	Name     string       `json:"name"`
	Path     string       `json:"path"`
	Modified string       `json:"modified"`
	Info     *PackageInfo `json:"info,omitempty"`
	Operator string       `json:"operator,omitempty"`
	Error    string       `json:"error,omitempty"`
}

func (d *driver) apiWLPackages(r *http.Request) (any, error) {
	dir := packagesDir()
	_ = os.MkdirAll(dir, 0o755)
	ents, err := os.ReadDir(dir)
	if err != nil {
		return nil, err
	}
	out := []wlPackageEntry{}
	for _, e := range ents {
		if e.IsDir() || !strings.EqualFold(filepath.Ext(e.Name()), ".mcfopota") {
			continue
		}
		p := filepath.Join(dir, e.Name())
		ent := wlPackageEntry{Name: e.Name(), Path: p}
		if fi, err := e.Info(); err == nil {
			ent.Modified = fi.ModTime().Format("2006-01-02 15:04")
		}
		if b, err := os.ReadFile(p); err != nil {
			ent.Error = err.Error()
		} else if info, err := validatePackage(b); err != nil {
			ent.Error = err.Error()
		} else {
			ent.Info = &info
			if info.SBPID != nil {
				ent.Operator = operatorName(*info.SBPID)
			}
		}
		out = append(out, ent)
	}
	sort.Slice(out, func(i, j int) bool { return out[i].Modified > out[j].Modified })
	return map[string]any{"dir": dir, "packages": out}, nil
}

var reSafeName = regexp.MustCompile(`[^A-Za-z0-9._-]+`)

func savePackage(name string, blob []byte, combos []string) (PackageInfo, error) {
	info, err := validatePackage(blob)
	if err != nil {
		return info, err
	}
	dir := packagesDir()
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return info, err
	}
	name = strings.TrimSuffix(reSafeName.ReplaceAllString(strings.TrimSpace(name), "-"), ".mcfopota")
	if name == "" {
		name = fmt.Sprintf("SBPID%d-%dcombos-%s", *info.SBPID, info.ComboCount, time.Now().Format("20060102-150405"))
	}
	p := filepath.Join(dir, name+".mcfopota")
	if err := core.WriteNew(p, blob, false); err != nil {
		if errors.Is(err, os.ErrExist) {
			return info, fmt.Errorf("a package named %s already exists", filepath.Base(p))
		}
		return info, err
	}
	if len(combos) > 0 {
		_ = os.WriteFile(strings.TrimSuffix(p, ".mcfopota")+".txt", []byte(strings.Join(combos, "\n")+"\n"), 0o644)
	}
	info.Output = p
	return info, nil
}

func (d *driver) apiWLBuild(r *http.Request) (any, error) {
	var req wlEditorReq
	if err := core.DecodeBody(r, &req); err != nil {
		return nil, err
	}
	combos, err := req.combos()
	if err != nil {
		return nil, err
	}
	if len(combos) == 0 {
		return nil, errors.New("the whitelist is empty — use Clear whitelist to remove one")
	}
	value, warnings, err := checkWhitelist(combos, req.Strict)
	if err != nil {
		return nil, err
	}
	sbpid, header, err := pullHeader(d.conf())
	if err != nil {
		return nil, err
	}
	blob, err := buildPackage(value, header, sbpid)
	if err != nil {
		return nil, err
	}
	info, err := savePackage(req.Name, blob, combos)
	if err != nil {
		return nil, err
	}
	info.Warnings = &warnings
	return info, nil
}

func (d *driver) apiWLClearPackage(r *http.Request) (any, error) {
	if err := core.RequirePOST(r); err != nil {
		return nil, err
	}
	sbpid, header, err := pullHeader(d.conf())
	if err != nil {
		return nil, err
	}
	blob, err := buildClearPackage(header, sbpid)
	if err != nil {
		return nil, err
	}
	return savePackage(fmt.Sprintf("SBPID%d-CLEAR-%s", sbpid, time.Now().Format("20060102-150405")), blob, nil)
}

func (d *driver) apiWLImport(r *http.Request) (any, error) {
	var req struct {
		Path string `json:"path"`
	}
	if err := core.DecodeBody(r, &req); err != nil {
		return nil, err
	}
	p := strings.Trim(strings.TrimSpace(req.Path), `"'`)
	b, err := os.ReadFile(expandHome(p))
	if err != nil {
		return nil, err
	}
	info, err := validatePackage(b)
	if err != nil {
		return nil, fmt.Errorf("not a valid whitelist package: %w", err)
	}
	return savePackage("imported-"+strings.TrimSuffix(filepath.Base(p), filepath.Ext(p))+"-"+time.Now().Format("150405"), b, info.Combinations)
}

func (d *driver) apiWLDeploy(r *http.Request) (any, error) {
	var req struct {
		Path       string `json:"path"`
		Live       bool   `json:"live"`
		Reboot     bool   `json:"reboot"`
		Verify     bool   `json:"verify"`
		Retarget   bool   `json:"retarget"`
		No909      bool   `json:"no_909"`
		Disable909 bool   `json:"disable_909"`
		AllowEmpty bool   `json:"allow_empty"`
	}
	if err := core.DecodeBody(r, &req); err != nil {
		return nil, err
	}
	abs, err := filepath.Abs(req.Path)
	if err != nil {
		return nil, err
	}
	if rel, err := filepath.Rel(packagesDir(), abs); err != nil || strings.HasPrefix(rel, "..") {
		return nil, errors.New("deploy only packages from the y5ctl packages folder")
	}
	blob, err := os.ReadFile(abs)
	if err != nil {
		return nil, err
	}
	cfg := d.conf()
	opts := DeployOptions{Yes: req.Live, Reboot: req.Reboot, Verify: req.Verify && req.Reboot, Retarget: req.Retarget,
		No909: req.No909, Disable909: req.Disable909, AllowEmpty: req.AllowEmpty}
	if !req.Live {
		release, err := acquireHostOperation(d.host, "whitelist preview")
		if err != nil {
			return nil, err
		}
		defer release()
		return wlDeploy(cfg, blob, opts, nil)
	}
	if tp.local() && opts.Reboot {
		return d.startDeviceDeploy(blob, opts)
	}
	return d.host.StartJob("deploy", func(logf func(string, ...any)) (any, error) {
		logf("Deploying %s", filepath.Base(abs))
		rep, err := wlDeploy(cfg, blob, opts, func(r DeployReport) {
			switch r.Result {
			case "PREPARED":
				logf("Backups saved to %s; uploading to %s", r.Backup, r.Destination)
			case "STAGED":
				logf("Package installed and verified on disk (device backup %s)", r.DeviceBackup)
			case "REBOOT-REQUESTED":
				logf("Rebooting the modem — the connection will drop for about 1–2 minutes")
				if opts.Verify {
					logf("Waiting for the modem to come back and apply the whitelist…")
				}
			case "APPLIED":
				logf("APPLIED — %d combos running for %s", r.Combos, r.Operator)
			case "CLEARED":
				logf("CLEARED — whitelist removed and feature 909 off")
			case "NOT-VERIFIED":
				logf("Not verified yet — the modem often needs a second reboot to apply")
			default:
				logf("%s", r.Result)
			}
		})
		if err != nil {
			logf("Error: %v", err)
		}
		return rep, err
	})
}

func (d *driver) apiWLRebootVerify(r *http.Request) (any, error) {
	if err := core.RequirePOST(r); err != nil {
		return nil, err
	}
	if tp.local() {
		return d.startDeviceReboot()
	}
	cfg := d.conf()
	return d.host.StartJob("reboot-verify", func(logf func(string, ...any)) (any, error) {
		old, err := devRead(cfg, "/proc/sys/kernel/random/boot_id")
		if err != nil {
			return nil, err
		}
		logf("Rebooting the modem — the connection will drop for about 1–2 minutes")
		_, _ = sshExec(cfg, "reboot", nil, 30*time.Second, false)
		deadline := time.Now().Add(300 * time.Second)
		for time.Now().Before(deadline) {
			time.Sleep(6 * time.Second)
			boot, err := devRead(cfg, "/proc/sys/kernel/random/boot_id")
			if err != nil || strings.TrimSpace(string(boot)) == strings.TrimSpace(string(old)) {
				continue
			}
			logf("Modem is back; checking the whitelist…")
			if !waitOnline(cfg, 120*time.Second) {
				break
			}
			st, err := liveState(cfg)
			if err != nil {
				logf("Check failed: %v", err)
				continue
			}
			finishVerify(&st, true)
			logf("Result: %s (%d combos running, %d in package)", st.Result, st.RunningCombos, st.OndiskPackageCombos)
			return st, nil
		}
		return nil, errors.New("the modem did not come back within 5 minutes")
	})
}
