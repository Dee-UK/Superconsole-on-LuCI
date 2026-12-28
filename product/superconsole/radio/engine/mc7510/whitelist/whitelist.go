// Package whitelist is the MC7510's CA whitelist: reading what is running and what is
// installed, building OPOTA packages, and staging one for the next boot. Nothing here
// restarts the modem. See docs/reference/mc7510/MC7510-WHITELIST.md.
package whitelist

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"syscall"
	"time"

	"modemctl/contract"
	"modemctl/control"
	"modemctl/mc7510/modem"
	"modemctl/mc7510/read"
	"modemctl/mtkca"
	"modemctl/mtkphy"
)

const (
	gid                  = 0x409
	fieldBytes           = 2016
	clearTerminatorBytes = 1
	feature909           = "SBP_CONFIG_CA_COMB_BY_SBPID"
	query909             = `AT+ESBP=7,"` + feature909 + `"`
	scope                = "Structure and grammar only; runtime application requires live verification."
	systemOwner          = 1000
)

var (
	knownBands = map[int]bool{1: true, 3: true, 7: true, 8: true, 20: true, 28: true, 32: true, 38: true, 40: true, 41: true, 42: true, 43: true, 77: true, 78: true}
	safeName   = regexp.MustCompile(`[^A-Za-z0-9._-]+`)
)

func sizeOf(combos []string) mtkca.SizeReport { return mtkca.Size(combos, fieldBytes) }

// Store is where packages live.
type Store struct {
	M    modem.Writer
	Root string // /mnt/vendor
	Dir  string // durable: built packages and backups
	Boot string // boot-ID file; empty uses the host kernel's /proc
}

func (s Store) packages() string { return filepath.Join(s.Dir, "packages") }

// path is the package a boot reads for a profile.
func (s Store) path(sbpid int) string {
	return filepath.Join(s.Root, "mdota2", "mtk_default", fmt.Sprintf("MTK_OPOTA_SBPID_%d.mcfopota", sbpid))
}

func (s Store) lteh() string {
	return filepath.Join(s.Root, "nvdata", "md", "NVRAM", "NVD_DATA", "LTEH_003")
}

func (s Store) active() (int, error) {
	raw, err := s.M.Read("AT+ESBP?")
	if err != nil {
		return 0, err
	}
	sbpid, err := mtkphy.ParseESBPActive(raw)
	if err != nil {
		return 0, err
	}
	if sbpid < 0 || sbpid > 65535 {
		return 0, errors.New("invalid SBPID")
	}
	return sbpid, nil
}

func (s Store) mustBe(expected int) error {
	got, err := s.active()
	if err != nil {
		return err
	}
	if got != expected {
		return errors.New("the active operator profile changed")
	}
	return nil
}

func optional(path string) ([]byte, error) {
	raw, err := os.ReadFile(path)
	if errors.Is(err, os.ErrNotExist) {
		return nil, nil
	}
	return raw, err
}

// Read is the Whitelist page's state: what the modem runs, what the next boot would
// load, and whether they agree. A stock package with no whitelist in it is not a
// failed whitelist, and is reported as what it is.
func (s Store) Read() (contract.Whitelist, error) {
	w, err := read.Whitelist(s.M)
	if err != nil {
		return w, err
	}
	if w.ActiveSBPID == nil {
		return w, nil
	}
	raw, err := optional(s.path(*w.ActiveSBPID))
	if err != nil {
		w.Result = "The installed package could not be read."
		return w, nil
	}
	if len(raw) == 0 {
		w.PackageKind = "none"
		if w.Feature909 == "off" && w.RunningCombos == 0 {
			w.Cleared, w.Result = true, "Cleared"
		} else {
			w.Result = fmt.Sprintf("No installed whitelist package; the modem reports %d running combinations. Activation is not verified.", w.RunningCombos)
		}
		return w, nil
	}
	info, err := installedInfo(raw)
	if err != nil {
		stock, stockErr := packageWithoutWhitelist(raw)
		if stockErr != nil || !stock {
			w.Result = "The installed package could not be verified."
			return w, nil
		}
		w.PackageKind, w.Result = "stock-settings", "Stock settings, no whitelist"
		w.Cleared = w.Feature909 == "off" && w.RunningCombos == 0
		if w.RunningCombos > 0 {
			w.Result = fmt.Sprintf("The stock package contains no whitelist, but the modem reports %d running combinations. Clearing is not verified.", w.RunningCombos)
		}
		return w, nil
	}
	count := info.ComboCount
	w.PackageKind, w.OndiskCombos, w.PackageSHA256 = "whitelist", &count, info.SHA256
	same := info.SBPID != nil && *info.SBPID == *w.ActiveSBPID
	switch {
	case same && w.Feature909 == "on" && w.RunningCombos > 0 && slicesEqual(w.Combos, info.Combinations):
		w.Applied, w.Result = true, "Applied"
	case same && w.Feature909 == "off" && w.RunningCombos == 0 && info.ClearBytes > 0:
		w.Cleared, w.Result = true, "Cleared"
	default:
		w.Result = s.activation(w, info)
	}
	return w, nil
}

func slicesEqual(a, b []string) bool {
	if len(a) != len(b) {
		return false
	}
	for i := range a {
		if a[i] != b[i] {
			return false
		}
	}
	return true
}

// Validate is the editor's check. It reads nothing from the modem.
func Validate(text string, expand, strict bool, minUL, maxUL int) map[string]any {
	out := map[string]any{"combos": []string{}, "warnings": []string{}, "error": ""}
	combos := mtkca.ParseText(text)
	var err error
	if expand {
		if combos, err = mtkca.ExpandList(combos, maxUL, minUL); err != nil {
			out["error"], out["size"] = err.Error(), sizeOf(nil)
			return out
		}
	}
	out["combos"], out["size"] = combos, sizeOf(combos)
	if _, warnings, err := check(combos, strict); err != nil {
		out["error"] = err.Error()
	} else {
		out["warnings"] = warnings
	}
	return out
}

func check(combos []string, strict bool) (string, []string, error) {
	base := make([]string, len(combos))
	for i, c := range combos {
		base[i] = strings.TrimSuffix(c, "-010")
	}
	_, warnings, err := mtkca.Check(base, strict, fieldBytes, knownBands, "MC7510")
	if err != nil {
		return "", nil, err
	}
	if size := sizeOf(combos); !size.Fits {
		return "", nil, fmt.Errorf("whitelist is %d bytes, over the %d-byte NVRAM array", size.UsedBytes, fieldBytes)
	}
	return strings.Join(combos, ";"), warnings, nil
}

// Packages lists what has been built.
func (s Store) Packages() map[string]any {
	type entry struct {
		Name     string       `json:"name"`
		Modified string       `json:"modified"`
		Info     *PackageInfo `json:"info,omitempty"`
		Error    string       `json:"error,omitempty"`
	}
	out := []entry{}
	found, _ := os.ReadDir(s.packages())
	for _, f := range found {
		if f.IsDir() || !strings.EqualFold(filepath.Ext(f.Name()), ".mcfopota") {
			continue
		}
		e := entry{Name: f.Name()}
		if fi, err := f.Info(); err == nil {
			e.Modified = fi.ModTime().Format("2006-01-02 15:04")
		}
		if raw, err := os.ReadFile(filepath.Join(s.packages(), f.Name())); err != nil {
			e.Error = err.Error()
		} else if info, err := validatePackage(raw); err != nil {
			e.Error = err.Error()
		} else {
			e.Info = &info
		}
		out = append(out, e)
	}
	sort.Slice(out, func(i, j int) bool { return out[i].Modified > out[j].Modified })
	return map[string]any{"packages": out}
}

func (s Store) saved(name string) ([]byte, error) {
	if name == "" || name != filepath.Base(name) || !strings.HasSuffix(name, ".mcfopota") {
		return nil, errors.New("choose a package")
	}
	return os.ReadFile(filepath.Join(s.packages(), name))
}

// template is the format the modem's own package uses, or stock SBPID 12 where the
// active profile has none, which is normal.
func (s Store) template() (int, []byte, error) {
	sbpid, err := s.active()
	if err != nil {
		return 0, nil, err
	}
	raw, err := optional(s.path(sbpid))
	if err != nil {
		return 0, nil, err
	}
	if len(raw) == 0 {
		if raw, err = os.ReadFile(s.path(12)); err != nil {
			return 0, nil, err
		}
	}
	header, err := packageTemplate(raw)
	if err != nil {
		return 0, nil, err
	}
	return sbpid, header, s.mustBe(sbpid)
}

func failed(detail string) contract.Outcome {
	return contract.Outcome{Result: contract.ResultFailed, Detail: detail}
}

func (s Store) save(name string, blob []byte, combos []string) (PackageInfo, error) {
	info, err := validatePackage(blob)
	if err != nil {
		return info, err
	}
	if err := os.MkdirAll(s.packages(), 0o700); err != nil {
		return info, err
	}
	name = strings.TrimSuffix(safeName.ReplaceAllString(strings.TrimSpace(name), "-"), ".mcfopota")
	if name == "" {
		name = fmt.Sprintf("SBPID%d-%dcombos-%s", *info.SBPID, info.ComboCount, time.Now().Format("20060102-150405"))
	}
	path := filepath.Join(s.packages(), name+".mcfopota")
	f, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o600)
	if err != nil {
		return info, fmt.Errorf("a package named %s already exists", filepath.Base(path))
	}
	defer f.Close()
	if _, err := f.Write(blob); err != nil {
		return info, err
	}
	if len(combos) > 0 {
		os.WriteFile(strings.TrimSuffix(path, ".mcfopota")+".txt", []byte(strings.Join(combos, "\n")+"\n"), 0o600)
	}
	info.Output = filepath.Base(path)
	return info, f.Sync()
}

// Build makes a package from the editor's list. Building touches nothing on the modem.
func (s Store) Build(t control.Task) contract.Outcome {
	text, _ := t.Data["text"].(string)
	expand, _ := t.Data["expand"].(bool)
	strict, _ := t.Data["strict"].(bool)
	name, _ := t.Data["name"].(string)
	minUL, _ := t.Data["minul"].(float64)
	maxUL, _ := t.Data["maxul"].(float64)
	combos := mtkca.ParseText(text)
	var err error
	if expand {
		if combos, err = mtkca.ExpandList(combos, int(maxUL), int(minUL)); err != nil {
			return failed(err.Error())
		}
	}
	if len(combos) == 0 {
		return failed("The whitelist is empty. Use a clear package to remove one.")
	}
	value, _, err := check(combos, strict)
	if err != nil {
		return failed(err.Error())
	}
	sbpid, header, err := s.template()
	if err != nil {
		return failed("The modem's package format could not be read: " + err.Error())
	}
	blob, err := buildPackage(value, header, sbpid)
	if err != nil {
		return failed(err.Error())
	}
	info, err := s.save(name, blob, combos)
	if err != nil {
		return failed(err.Error())
	}
	return contract.Outcome{Result: contract.ResultVerified, Detail: fmt.Sprintf("%d combinations packaged as %s. Nothing has been installed.", info.ComboCount, info.Output)}
}

// BuildClear makes the package that removes a whitelist.
func (s Store) BuildClear(control.Task) contract.Outcome {
	sbpid, header, err := s.template()
	if err != nil {
		return failed("The modem's package format could not be read: " + err.Error())
	}
	blob, err := buildClearPackage(header, sbpid)
	if err != nil {
		return failed(err.Error())
	}
	info, err := s.save(fmt.Sprintf("SBPID%d-clear-%s", sbpid, time.Now().Format("20060102-150405")), blob, nil)
	if err != nil {
		return failed(err.Error())
	}
	return contract.Outcome{Result: contract.ResultVerified, Detail: "Clear package built as " + info.Output + ". Nothing has been installed."}
}

// Preview checks a package as an install would, and changes nothing.
func (s Store) Preview(t control.Task) contract.Outcome {
	p, err := s.prepare(t)
	if err != nil {
		return failed(err.Error())
	}
	if p.clear {
		return contract.Outcome{Result: contract.ResultVerified, Detail: fmt.Sprintf("Ready to clear the whitelist for profile %d, preserving %d other settings records. Clearing may require two restarts to update saved and running state. Nothing has been changed.", p.sbpid, p.info.PreservedRecords)}
	}
	return contract.Outcome{Result: contract.ResultVerified, Detail: fmt.Sprintf("Ready to install %d combinations for profile %d, preserving %d other settings records. Nothing has been changed.", p.info.ComboCount, p.sbpid, p.info.PreservedRecords)}
}

type prepared struct {
	pkg, original []byte
	sbpid         int
	path          string
	info          PackageInfo
	clear         bool
}

// prepare holds every check that must pass before a change. Feature 909 on with an
// empty list stopped LTE and NSA attaching on 10 October, so an empty package is only
// accepted as an explicit empty-string clear, which turns the feature off.
// Other settings are copied byte-for-byte from the installed package, never from the uploaded artifact.
// Packages must match the local template and operator profile; firmware names do
// not determine admission.
func (s Store) prepare(t control.Task) (prepared, error) {
	var p prepared
	name, _ := t.Data["package"].(string)
	var err error
	if p.pkg, err = s.saved(name); err != nil {
		return p, err
	}
	if p.info, err = validatePackage(p.pkg); err != nil {
		return p, err
	}
	wantClear, _ := t.Data["clear"].(bool)
	if wantClear && len(p.info.Combinations) != 0 {
		return p, errors.New("a clear package must contain an empty whitelist")
	}
	if len(p.info.Combinations) == 0 {
		if !wantClear || p.info.ClearBytes != clearTerminatorBytes {
			return p, errors.New("rebuild the empty-string clear package here and explicitly select clear; feature 909 must turn off")
		}
		p.clear = true
	}
	if p.sbpid, err = s.active(); err != nil {
		return p, err
	}
	if p.info.SBPID == nil || *p.info.SBPID != p.sbpid {
		return p, fmt.Errorf("this package is for another operator profile; the active one is %d. Build it again here", p.sbpid)
	}
	p.path = s.path(p.sbpid)
	if p.original, err = optional(p.path); err != nil {
		return p, err
	}
	_, header, err := s.template()
	if err != nil {
		return p, err
	}
	if !samePackageVersion(p.pkg, header) {
		return p, errors.New("this package's header does not match the modem's local template. Build it again here")
	}
	if len(p.original) > 0 {
		merged, _, err := mergeWhitelist(p.original, p.pkg)
		if err != nil {
			return p, fmt.Errorf("the installed settings could not be preserved: %w", err)
		}
		p.pkg = merged
		if p.info, err = installedInfo(merged); err != nil {
			return p, err
		}
	}
	return p, nil
}

func (s Store) feature(on bool) error {
	value := 0
	if on {
		value = 1
	}
	if _, err := s.M.Raw(fmt.Sprintf(`AT+ESBP=5,"%s",%d`, feature909, value)); err != nil {
		return err
	}
	raw, err := s.M.Read(query909)
	if err != nil {
		return err
	}
	got, err := mtkphy.ParseESBPFlag(raw)
	if err != nil {
		return err
	}
	if got != on {
		return errors.New("feature 909 did not reach the requested state")
	}
	return nil
}

// Deploy stages a package for the next boot, and leaves a restart to the person. The
// feature goes off before a clear package is staged, so that an interrupted install
// cannot leave an enabled empty whitelist ready to boot.
func (s Store) Deploy(t control.Task) contract.Outcome {
	p, err := s.prepare(t)
	if err != nil {
		return failed(err.Error())
	}
	boot, err := s.bootID()
	if err != nil {
		return failed("The boot ID could not be read, so activation could not be tracked: " + err.Error())
	}
	stamp := time.Now().UTC().Format("20060102T150405.000000000")
	nvram, err := os.ReadFile(s.lteh())
	if err != nil {
		return failed("The running whitelist could not be backed up: " + err.Error())
	}
	backup := filepath.Join(s.Dir, "backups", "wl-backup-"+stamp)
	if err := os.MkdirAll(backup, 0o700); err != nil {
		return failed(err.Error())
	}
	state, _ := s.Read()
	before, _ := json.Marshal(state)
	for name, data := range map[string][]byte{filepath.Base(p.path): p.original, "LTEH_003.before": nvram, "state.before.json": before, "package.to-install.mcfopota": p.pkg} {
		if err := os.WriteFile(filepath.Join(backup, name), data, 0o600); err != nil {
			return failed(err.Error())
		}
	}
	receipt := installReceipt{SBPID: p.sbpid, SHA256: p.info.SHA256, Clear: p.clear, Boot: boot, Installed: false}
	if err := s.saveReceipt(receipt); err != nil {
		return failed("The install record could not be saved, so nothing was changed: " + err.Error())
	}
	if p.clear {
		t.Progress("Turning feature 909 off")
		if err := s.feature(false); err != nil {
			return failed("Feature 909 could not be turned off, so nothing was installed: " + err.Error())
		}
	}
	t.Progress("Installing the package")
	if err := s.install(p, stamp); err != nil {
		return contract.Outcome{Result: contract.ResultUnknown, Detail: "The install did not finish: " + err.Error() + ". A backup is in " + filepath.Base(backup) + "."}
	}
	if !p.clear {
		if err := s.feature(true); err != nil {
			return contract.Outcome{Result: contract.ResultUnknown, Detail: "The package is installed, but feature 909 is not confirmed: " + err.Error()}
		}
	}
	receipt.Installed = true
	if err := s.saveReceipt(receipt); err != nil {
		return contract.Outcome{Result: contract.ResultUnknown, Detail: "The package is installed, but its activation record could not be saved. Verify the running list before retrying: " + err.Error()}
	}
	if p.clear {
		return contract.Outcome{Result: contract.ResultAcknowledged, Detail: fmt.Sprintf("Empty-string clear installed, preserving %d other settings records. Restart the modem to clear saved state, then check the running list. If it remains, restart once more. Clearing is only confirmed by empty modem readback.", p.info.PreservedRecords)}
	}
	return contract.Outcome{Result: contract.ResultAcknowledged, Detail: fmt.Sprintf("Installed %d combinations, preserving %d other settings records. Restart the modem to apply them, then check the running list here.", p.info.ComboCount, p.info.PreservedRecords)}
}

// install replaces the package atomically, after one more check that nothing moved. The
// partition keeps its own backup, as the console always did.
func (s Store) install(p prepared, stamp string) error {
	temporary := p.path + ".sc-" + stamp
	f, err := os.OpenFile(temporary, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o644)
	if err != nil {
		return err
	}
	_, err = f.Write(p.pkg)
	if err == nil {
		err = f.Sync()
	}
	if closed := f.Close(); err == nil {
		err = closed
	}
	if err != nil {
		os.Remove(temporary)
		return err
	}
	if got, err := os.ReadFile(temporary); err != nil || !bytes.Equal(got, p.pkg) {
		os.Remove(temporary)
		return errors.New("the staged package did not read back")
	}
	if err := s.mustBe(p.sbpid); err != nil {
		os.Remove(temporary)
		return err
	}
	if got, err := optional(p.path); err != nil || !bytes.Equal(got, p.original) {
		os.Remove(temporary)
		return errors.New("the installed package changed during this install")
	}
	kept := filepath.Join(s.Root, "mdota2", "wl-backup-"+stamp)
	if err := os.Mkdir(kept, 0o755); err != nil {
		os.Remove(temporary)
		return err
	}
	if len(p.original) > 0 {
		if err := os.WriteFile(filepath.Join(kept, filepath.Base(p.path)), p.original, 0o644); err != nil {
			return err
		}
	}
	nvram, err := os.ReadFile(s.lteh())
	if err != nil {
		return err
	}
	if err := os.WriteFile(filepath.Join(kept, "LTEH_003"), nvram, 0o644); err != nil {
		return err
	}
	if err := os.Chown(temporary, systemOwner, systemOwner); err != nil && !errors.Is(err, syscall.EPERM) {
		return err
	}
	if err := os.Rename(temporary, p.path); err != nil {
		return err
	}
	syscall.Sync()
	if got, err := os.ReadFile(p.path); err != nil || !bytes.Equal(got, p.pkg) {
		return errors.New("the installed package did not read back")
	}
	return nil
}
