package t830

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"time"

	"modemctl/contract"
	"modemctl/control"
	"modemctl/mtkca"
	"modemctl/mtkphy"
	"modemctl/providers/mtkendc"
)

// CA Whitelist on the T830: the modem's CA-combination whitelist is NV item LID 0xee0a /
// GID 0x409, delivered as the active operator profile's OP-OTA package
// (MTK_OPOTA_SBPID_<n>.mcfopota in the modem island) and used while the profile flag
// SBP_CONFIG_CA_COMB_BY_SBPID is on. Packages are built and checked by the shared
// mtkca code (the reviewed MC7510 format). The platform adapter reads the state and
// installs packages; the first install keeps the stock package as the undo. The modem
// reads a package when it starts, so an install applies after a router restart.
// Observed 9 Dec 2026 (product-scan-ca-probe, nsmith1979's ER701): active profile 11, flag 0,
// CA switch 1, empty running list; the stock SBPID 11 package is a one-byte clear
// whitelist in the same framing.

const (
	wlName        = "whitelist"
	wlPackagesDir = "packages"
	wlPackageMax  = 50
)

var (
	wlKinds       = map[string]bool{"wl_build": true, "wl_clear_build": true, "wl_preview": true, "wl_deploy": true}
	wlPackageName = regexp.MustCompile(`^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$`)
)

type whitelist struct {
	run controller
	dir string
}

// WLState is the running whitelist and the installed package, as the page shows them.
type WLState struct {
	ActiveSBPID         int      `json:"active_sbpid"`
	Operator            string   `json:"operator,omitempty"`
	Feature909          string   `json:"feature_909"` // on or off
	CASwitch            *bool    `json:"ca_switch"`
	RunningCombos       int      `json:"running_combos"`
	Combos              []string `json:"combos"`
	OndiskPackageCombos *int     `json:"ondisk_package_combos"`
	PackageSHA256       string   `json:"package_sha256,omitempty"`
	MatchesPackage      bool     `json:"matches_package"`
	Applied             bool     `json:"applied"`
	Cleared             bool     `json:"cleared"`
	StockKept           bool     `json:"stock_kept"`
	Result              string   `json:"result"`
}

// WLPackage is one saved package.
type WLPackage struct {
	Name     string         `json:"name"`
	Modified string         `json:"modified,omitempty"`
	Info     *mtkca.Package `json:"info,omitempty"`
	Error    string         `json:"error,omitempty"`
}

type wlLive struct {
	sbpid         int
	flag          bool
	ecasw         *bool
	running       []string
	current       []byte
	stock         []byte
	stockKept     bool
	currentExists bool
}

func (w whitelist) ctx() (context.Context, context.CancelFunc) {
	return context.WithTimeout(context.Background(), 45*time.Second)
}

// live reads the modem's whitelist state and the profile's packages.
func (w whitelist) live() (wlLive, error) {
	var l wlLive
	ctx, cancel := w.ctx()
	defer cancel()
	out, err := w.run(ctx, "wl-state", "")
	if err != nil {
		return l, errors.New("the modem's whitelist state could not be read")
	}
	head, ecacomb, found := strings.Cut(out, "--ecacomb--")
	if !found {
		return l, errors.New("the modem's whitelist state was incomplete")
	}
	for _, line := range strings.Split(head, "\n") {
		k, v, _ := strings.Cut(strings.TrimSpace(line), "=")
		switch k {
		case "sbpid":
			l.sbpid, err = strconv.Atoi(v)
			if err != nil || l.sbpid < 0 || l.sbpid > 65535 {
				return l, errors.New("the operator profile could not be read")
			}
		case "flag":
			l.flag = v == "1"
		case "ecasw":
			on := v == "1"
			l.ecasw = &on
		}
	}
	if l.running, err = mtkphy.ParseECACOMB(strings.TrimSpace(ecacomb)); err != nil {
		return l, errors.New("the running whitelist could not be read")
	}
	ctx2, cancel2 := w.ctx()
	defer cancel2()
	files, err := w.run(ctx2, "wl-read", strconv.Itoa(l.sbpid))
	if err != nil {
		return l, errors.New("the operator package could not be read")
	}
	for _, line := range strings.Split(files, "\n") {
		name, value, _ := strings.Cut(strings.TrimSpace(line), " ")
		b, e := hex.DecodeString(value)
		if e != nil {
			return l, errors.New("the operator package reply was unreadable")
		}
		switch name {
		case "current":
			l.current, l.currentExists = b, value != ""
		case "stock":
			l.stock, l.stockKept = b, value != ""
		}
	}
	return l, nil
}

func (w whitelist) state(l wlLive) WLState {
	s := WLState{ActiveSBPID: l.sbpid, Operator: fmt.Sprintf("Profile %d", l.sbpid), Feature909: "off", CASwitch: l.ecasw,
		RunningCombos: len(l.running), Combos: l.running, StockKept: l.stockKept, Result: "NOT-VERIFIED"}
	if l.flag {
		s.Feature909 = "on"
	}
	if s.Combos == nil {
		s.Combos = []string{}
	}
	if l.currentExists {
		sum := sha256.Sum256(l.current)
		s.PackageSHA256 = hex.EncodeToString(sum[:])
		if p, err := mtkca.ValidatePackage(l.current); err == nil {
			n := p.ComboCount
			s.OndiskPackageCombos = &n
			s.MatchesPackage = equalCombos(p.Combinations, l.running)
			s.Applied = l.flag && n > 0 && s.MatchesPackage
			s.Cleared = !l.flag && p.ClearBytes > 0 && len(l.running) == 0
		}
	}
	switch {
	case s.Applied:
		s.Result = "APPLIED"
	case s.Cleared:
		s.Result = "CLEAR"
	}
	return s
}

func equalCombos(a, b []string) bool {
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

// read answers get_whitelist: the state and the saved packages.
func (w whitelist) read() response {
	l, err := w.live()
	if err != nil {
		return failure("temporarily_unavailable", err.Error()+" Refresh to retry.", true)
	}
	return reply(map[string]any{"state": w.state(l), "packages": w.packages(), "operator": fmt.Sprintf("Profile %d", l.sbpid)})
}

func (w whitelist) packageDir() string { return filepath.Join(w.dir, wlPackagesDir) }

func (w whitelist) packages() []WLPackage {
	out := []WLPackage{}
	entries, err := os.ReadDir(w.packageDir())
	if err != nil {
		return out
	}
	for _, e := range entries {
		name := strings.TrimSuffix(e.Name(), ".mcfopota")
		if e.IsDir() || name == e.Name() || !wlPackageName.MatchString(name) {
			continue
		}
		p := WLPackage{Name: name}
		if fi, err := e.Info(); err == nil {
			p.Modified = fi.ModTime().UTC().Format(time.RFC3339)
		}
		if b, err := w.load(name); err != nil {
			p.Error = err.Error()
		} else if info, err := mtkca.ValidatePackage(b); err != nil {
			p.Error = err.Error()
		} else {
			p.Info = &info
		}
		out = append(out, p)
	}
	sort.Slice(out, func(i, j int) bool { return out[i].Modified > out[j].Modified })
	return out
}

func (w whitelist) load(name string) ([]byte, error) {
	if !wlPackageName.MatchString(name) {
		return nil, errors.New("invalid package name")
	}
	f, err := os.Open(filepath.Join(w.packageDir(), name+".mcfopota"))
	if err != nil {
		return nil, errors.New("package not found")
	}
	defer f.Close()
	b := make([]byte, mtkca.MaxPackageBytes+1)
	n, _ := f.Read(b)
	if n > mtkca.MaxPackageBytes {
		return nil, errors.New("package too large")
	}
	return b[:n], nil
}

func (w whitelist) save(name string, b []byte) error {
	if !wlPackageName.MatchString(name) {
		return errors.New("invalid package name")
	}
	if entries, _ := os.ReadDir(w.packageDir()); len(entries) >= wlPackageMax {
		return errors.New("too many saved packages")
	}
	if err := os.MkdirAll(w.packageDir(), 0o700); err != nil {
		return err
	}
	path := filepath.Join(w.packageDir(), name+".mcfopota")
	if _, err := os.Stat(path); err == nil {
		return errors.New("a package with that name exists")
	}
	if err := os.WriteFile(path+".new", b, 0o600); err != nil {
		return err
	}
	return os.Rename(path+".new", path)
}

// WLValidation answers plan_whitelist; Error is a grammar problem for the page to show.
type WLValidation struct {
	Combos   []string         `json:"combos"`
	Warnings []string         `json:"warnings"`
	Size     mtkca.SizeReport `json:"size"`
	Error    string           `json:"error,omitempty"`
}

func wlValidate(data map[string]any, bands []int) WLValidation {
	text, _ := data["text"].(string)
	strict, _ := data["strict"].(bool)
	expand, _ := data["expand"].(bool)
	minul, maxul := wlInt(data, "minul", 0, 0, 2), wlInt(data, "maxul", 2, 0, 2)
	v := WLValidation{Combos: []string{}, Warnings: []string{}}
	if len(text) > 65536 {
		v.Error = "The list is too long."
		return v
	}
	combos := mtkca.ParseText(text)
	if len(combos) == 0 {
		v.Error = "Enter at least one CA combination."
		return v
	}
	if expand {
		var err error
		if combos, err = mtkca.ExpandList(combos, maxul, minul); err != nil {
			v.Error = err.Error()
			return v
		}
	}
	known := map[int]bool{}
	for _, band := range bands {
		known[band] = true
	}
	if strict && len(known) == 0 {
		v.Error = "Supported modem bands are unavailable; retry before a strict check."
		return v
	}
	bandUnknown := len(known) == 0
	if bandUnknown {
		// Grammar can be checked offline without inventing hardware capabilities.
		for _, combo := range combos {
			for _, part := range strings.Split(combo, "-") {
				if band, ok, _ := mtkca.SplitComponent(part); ok {
					known[band] = true
				}
			}
		}
	}
	_, warnings, err := mtkca.Check(combos, strict, mtkca.FieldBytes, known, "reported modem")
	if bandUnknown {
		warnings = append(warnings, "Band support is unavailable; only grammar and size were checked.")
	}
	v.Combos, v.Size = combos, mtkca.Size(combos, mtkca.FieldBytes)
	if err != nil {
		v.Error = err.Error()
		return v
	}
	if warnings != nil {
		v.Warnings = warnings
	}
	if !v.Size.Fits {
		v.Error = fmt.Sprintf("The list needs %d bytes; the modem holds %d.", v.Size.UsedBytes, mtkca.FieldBytes)
	}
	return v
}

func wlInt(data map[string]any, key string, def, low, high int) int {
	f, ok := data[key].(float64)
	if !ok || f != float64(int(f)) || int(f) < low || int(f) > high {
		return def
	}
	return int(f)
}

// wlPlan checks a whitelist request before it becomes a job.
func wlPlan(kind string, data map[string]any, bands []int) (control.Operation, error) {
	refuse := func(msg string) (control.Operation, error) {
		return control.Operation{}, control.Refusal{Code: "invalid_request", Message: msg}
	}
	op := control.Operation{Kind: kind, Data: data, Guard: 5 * time.Minute}
	switch kind {
	case "wl_build":
		if v := wlValidate(data, bands); v.Error != "" {
			return refuse(v.Error)
		}
		if name, _ := data["name"].(string); name != "" && !wlPackageName.MatchString(name) {
			return refuse("Use letters, digits, '-' and '_' for the package name.")
		}
		op.Summary = []string{"Build a CA whitelist package for the active operator profile. Nothing on the modem changes."}
	case "wl_clear_build":
		op.Summary = []string{"Save the stock (clear) package for the active operator profile. Nothing on the modem changes."}
	case "wl_preview", "wl_deploy":
		if name, _ := data["package"].(string); !wlPackageName.MatchString(name) {
			return refuse("Choose a saved package.")
		}
		op.Summary = []string{"Check the chosen package against the modem's active operator profile."}
		if kind == "wl_deploy" {
			op.Summary = []string{"Install the chosen CA whitelist package. The modem uses it after the router restarts; the stock package is kept as the undo."}
		}
	default:
		return refuse("This change is not available.")
	}
	return op, nil
}

func wlStamp() string { return time.Now().UTC().Format("20060102T150405Z") }

// workers are the whitelist job kinds.
func (w whitelist) workers() map[string]control.Worker {
	m := map[string]control.Worker{}
	for kind := range wlKinds {
		kind := kind
		m[kind] = func(t control.Task) contract.Outcome { return w.work(kind, t) }
	}
	return m
}

// work runs one whitelist job.
func (w whitelist) work(kind string, t control.Task) contract.Outcome {
	failed := func(msg string) contract.Outcome { return contract.Outcome{Result: contract.ResultFailed, Detail: msg} }
	t.Progress("Reading the modem's whitelist state")
	l, err := w.live()
	if err != nil {
		return failed(err.Error())
	}
	template := l.stock
	if len(template) == 0 {
		template = l.current
	}
	switch kind {
	case "wl_build":
		v := wlValidate(t.Data, (Device{Run: w.run}).supportedLTE())
		if v.Error != "" {
			return failed(v.Error)
		}
		tpl, err := mtkca.PackageTemplate(template)
		if err != nil {
			return failed("The stock operator package cannot serve as a template: " + err.Error())
		}
		pkg, err := mtkca.BuildPackage(v.Combos, tpl, l.sbpid)
		if err != nil {
			return failed(err.Error())
		}
		info, err := mtkca.ValidatePackage(pkg)
		if err != nil {
			return failed("The built package did not validate: " + err.Error())
		}
		name, _ := t.Data["name"].(string)
		if name == "" {
			name = fmt.Sprintf("sbpid%d-%dcombos-%s", l.sbpid, info.ComboCount, wlStamp())
		}
		if err := w.save(name, pkg); err != nil {
			return failed(err.Error())
		}
		return contract.Outcome{Result: contract.ResultVerified, Detail: fmt.Sprintf("Package %s built: %d combinations, %d of %d bytes.", name, info.ComboCount, info.Size.UsedBytes, mtkca.FieldBytes)}
	case "wl_clear_build":
		info, err := mtkca.ValidatePackage(template)
		if err != nil || info.ClearBytes == 0 {
			return failed("The stock operator package is not a clear whitelist, so no clear package was saved.")
		}
		name := fmt.Sprintf("sbpid%d-clear-%s", l.sbpid, wlStamp())
		if err := w.save(name, template); err != nil {
			return failed(err.Error())
		}
		return contract.Outcome{Result: contract.ResultVerified, Detail: "Clear package " + name + " saved (the stock package)."}
	}
	name, _ := t.Data["package"].(string)
	pkg, err := w.load(name)
	if err != nil {
		return failed(err.Error())
	}
	info, err := mtkca.ValidatePackage(pkg)
	if err != nil {
		return failed("The package did not validate: " + err.Error())
	}
	if info.SBPID != l.sbpid {
		return failed(fmt.Sprintf("The package is for operator profile %d; the active profile is %d.", info.SBPID, l.sbpid))
	}
	if !mtkca.SameVersion(pkg, template) {
		return failed("The package was built for a different modem firmware; rebuild it.")
	}
	clear := info.ClearBytes > 0
	if kind == "wl_preview" {
		what := fmt.Sprintf("%d combinations", info.ComboCount)
		if clear {
			what = "a clear whitelist (the modem's own combinations)"
		}
		return contract.Outcome{Result: contract.ResultAcknowledged, Detail: fmt.Sprintf("Package %s: %s for profile %d. Installing it turns the whitelist flag %s and needs a router restart.", name, what, l.sbpid, map[bool]string{true: "off", false: "on"}[clear])}
	}
	// Deploy. A clear package turns the flag off first, so an interrupted install cannot
	// leave the flag on with an empty list.
	if clear {
		t.Progress("Turning the whitelist flag off")
		if err := w.flag(false); err != nil {
			return failed(err.Error())
		}
	}
	t.Progress("Installing the package")
	sum := sha256.Sum256(pkg)
	want := hex.EncodeToString(sum[:])
	ctx, cancel := w.ctx()
	out, err := w.run(ctx, "wl-install", strconv.Itoa(l.sbpid)+" "+hex.EncodeToString(pkg))
	cancel()
	if err != nil || strings.TrimSpace(out) != "sha256="+want {
		return failed("The package was not installed as sent; the previous package may still be in place. Refresh to check.")
	}
	if !clear {
		t.Progress("Turning the whitelist flag on")
		if err := w.flag(true); err != nil {
			return failed(err.Error() + " The package is installed; install the clear package to undo it.")
		}
	}
	return contract.Outcome{Result: contract.ResultAcknowledged, Detail: fmt.Sprintf("Package %s installed (%d combinations). Restart the router to apply it, then refresh this page to check the running list.", name, info.ComboCount)}
}

func (w whitelist) flag(on bool) error {
	v := "0"
	if on {
		v = "1"
	}
	ctx, cancel := w.ctx()
	defer cancel()
	out, err := w.run(ctx, "wl-flag", v)
	if err != nil || strings.TrimSpace(out) != "flag="+v {
		return errors.New("the whitelist flag did not change")
	}
	return nil
}

// The T830 adapter exposes the reporting check independently of list selectors.
// Only typed operations cross the platform boundary.
func (w whitelist) endc(command string) (string, error) {
	var action string
	switch command {
	case mtkendc.LTECheckRead:
		action = "read"
	case mtkendc.LTECheckSet + "1":
		action = "enable"
	case mtkendc.LTECheckSet + "0":
		action = "disable"
	case "AT+CFUN?":
		action = "status"
	case "AT+CFUN=4":
		action = "flight"
	case "AT+CFUN=1":
		action = "resume"
	default:
		return "", errors.New("unsupported EN-DC operation")
	}
	ctx, cancel := w.ctx()
	defer cancel()
	return w.run(ctx, "endc-check", action)
}

func (w whitelist) applyLTECheck(t control.Task) contract.Outcome {
	return mtkendc.Exchange(w.endc).Apply(t.Data)
}
