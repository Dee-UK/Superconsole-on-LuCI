//go:build operatortool

package mc7510

// MC7510 whitelist workflow. The v4 AES-CBC codec is in wl_package.go.
// AT commands use the on-device ubus service through the configured SSH key.
// Package validation proves structure, not modem/runtime compatibility.

import (
	"bytes"
	"context"
	"encoding/binary"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"time"

	"modemctl/mtkca"
	"modemctl/mtkphy"
)

const (
	wlGID             = 0x409
	wlFieldArrayBytes = 2016
	wlDevLTEH         = "/mnt/vendor/nvdata/md/NVRAM/NVD_DATA/LTEH_003"
	// wlNVRAMWhitelistOffset is where the applied whitelist text begins in
	// LTEH_003: after the 160-byte NVRAM file header; retained for backups
	// and fallback when the direct AT read is unavailable.
	wlNVRAMWhitelistOffset = 160
	wlFeature909           = "SBP_CONFIG_CA_COMB_BY_SBPID"
	wlAT909Query           = `AT+ESBP=7,"` + wlFeature909 + `"`
	wlScope                = "Structure and grammar only; runtime application requires live verification."
)

var (
	wlKnownBands = map[int]bool{1: true, 3: true, 7: true, 8: true, 20: true, 28: true, 32: true, 38: true, 40: true, 41: true}
	// Known operator profiles (SBPID → operator), for display only.
	wlOperatorNames = map[int]string{11: "Three UK", 15: "O2 UK"}

	reOperatorTag = regexp.MustCompile(`^(0|[1-9][0-9]*)_NA_NA$`)
	reATOK        = regexp.MustCompile(`(?m)^OK\s*$`)
	reESBPActive  = regexp.MustCompile(`(?m)^\+ESBP:\s*0\s*,\s*(\d+)\s*,`)
	reESBPFlag    = regexp.MustCompile(`(?m)^\+ESBP:\s*([01])\s*$`)
)

func operatorName(sbpid int) string {
	if n, ok := wlOperatorNames[sbpid]; ok {
		return n
	}
	return fmt.Sprintf("SBPID %d", sbpid)
}

// ---------------------------------------------------------------- grammar (shared mtkca)

// SizeReport is the NVRAM footprint of a combo list (see mtkca).
type SizeReport = mtkca.SizeReport

func wlSizeReport(combos []string) SizeReport { return mtkca.Size(combos, wlFieldArrayBytes) }

func expandList(combos []string, maxul, minul int) ([]string, error) {
	// No BCS selector suffix: the trailing -NNN (e.g. -010) is an optional
	// bandwidth-combination-set bitmap, and omitting it selects the broadest
	// set. The proven, currently-applied 72-combo list carries no suffix.
	return mtkca.ExpandList(combos, maxul, minul)
}

func checkWhitelist(combos []string, strictBands bool) (string, []string, error) {
	base := make([]string, len(combos))
	for i, c := range combos {
		base[i] = strings.TrimSuffix(c, "-010")
	}
	_, warnings, err := mtkca.Check(base, strictBands, wlFieldArrayBytes, wlKnownBands, "MC7510")
	if err != nil {
		return "", nil, err
	}
	size := wlSizeReport(combos)
	if !size.Fits {
		return "", nil, fmt.Errorf("whitelist is %d bytes incl NUL, over the %d-byte NVRAM array", size.UsedBytes, wlFieldArrayBytes)
	}
	return strings.Join(combos, ";"), warnings, nil
}

func parseComboText(data string) []string { return mtkca.ParseText(data) }

func isASCII(b []byte) bool {
	for _, c := range b {
		if c >= 0x80 {
			return false
		}
	}
	return true
}

// ---------------------------------------------------------------- device access

// sshExec runs a remote command over SSH with optional stdin, returning raw
// (binary-safe) stdout.
func sshExec(cfg Config, remote string, stdin []byte, timeout time.Duration, check bool) ([]byte, error) {
	// On the device the transport runs locally and needs no SSH host; the
	// desktop keeps requiring a configured root SSH host.
	if !tp.local() && !validSSHHost(cfg.SSHHost) {
		return nil, errors.New("configure an existing root SSH host first")
	}
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	cmd := tp.shell(ctx, cfg, remote)
	if stdin != nil {
		cmd.Stdin = bytes.NewReader(stdin)
	}
	var stdout, stderr bytes.Buffer
	cmd.Stdout = &stdout
	cmd.Stderr = &stderr
	err := cmd.Run()
	if ctx.Err() == context.DeadlineExceeded {
		return stdout.Bytes(), fmt.Errorf("SSH timed out after %s", timeout)
	}
	if check && err != nil {
		return stdout.Bytes(), errors.New(sshFailureDetail(stderr.String(), err))
	}
	return stdout.Bytes(), nil
}

func devRead(cfg Config, path string) ([]byte, error) {
	return sshExec(cfg, "cat "+shellQuote(path), nil, 30*time.Second, true)
}

// wlAT requires a complete ATCI response and final AT OK (not just exit zero).
func wlAT(cfg Config, command string) (string, error) {
	text, err := sshAT(cfg, command)
	if err != nil {
		return "", err
	}
	if strings.Contains(text, "ERROR") || !reATOK.MatchString(text) {
		return "", fmt.Errorf("%s: command failed or incomplete: %s", command, text)
	}
	return text, nil
}

func activeProfile(cfg Config) (int, error) {
	text, err := wlAT(cfg, "AT+ESBP?")
	if err != nil {
		return 0, err
	}
	m := reESBPActive.FindAllStringSubmatch(text, -1)
	if len(m) != 1 {
		return 0, errors.New("cannot determine a unique active SIM-0 SBPID")
	}
	v, err := strconv.Atoi(m[0][1])
	if err != nil {
		return 0, errors.New("invalid SBPID")
	}
	if _, err := packagePath(v); err != nil {
		return 0, err
	}
	return v, nil
}

func assertProfile(cfg Config, expected int) error {
	got, err := activeProfile(cfg)
	if err != nil {
		return err
	}
	if got != expected {
		return errors.New("active operator profile changed; aborting")
	}
	return nil
}

func feature909On(text string) (bool, error) {
	m := reESBPFlag.FindStringSubmatch(text)
	if m == nil {
		return false, errors.New("cannot parse feature 909 response")
	}
	return m[1] == "1", nil
}

// pullHeader uses the active package or stock SBPID-12 as a format template.
// Missing active packages are normal on P35/P38 (notably SBPID 11).
func pullHeader(cfg Config) (int, []byte, error) {
	sbpid, err := activeProfile(cfg)
	if err != nil {
		return 0, nil, err
	}
	path, _ := packagePath(sbpid)
	data, err := readOptionalPackage(cfg, path)
	if err != nil {
		return 0, nil, err
	}
	if len(data) == 0 {
		data, err = devRead(cfg, "/mnt/vendor/mdota2/mtk_default/MTK_OPOTA_SBPID_12.mcfopota")
		if err != nil {
			return 0, nil, err
		}
	}
	header, err := packageTemplate(data)
	if err != nil {
		return 0, nil, err
	}
	if err = assertProfile(cfg, sbpid); err != nil {
		return 0, nil, err
	}
	return sbpid, header, nil
}

// LiveState is the read-only live whitelist/909 state of the modem.
type LiveState struct {
	ActiveSBPID         int      `json:"active_sbpid"`
	Feature909          string   `json:"feature_909"`
	ECASW               string   `json:"ecasw"`
	Combos              []string `json:"combos"`
	RunningCombos       int      `json:"running_combos"`
	OndiskPackageCombos int      `json:"ondisk_package_combos"`
	PackageSBPID        *int     `json:"package_sbpid"`
	PackageSHA256       string   `json:"package_sha256"`
	PackageKind         string   `json:"package_kind,omitempty"`
	MatchesPackage      bool     `json:"matches_package"`
	Cleared             bool     `json:"cleared"`
	Applied             bool     `json:"applied"`
	MatchesExpected     *bool    `json:"matches_expected,omitempty"`
	Result              string   `json:"result,omitempty"`
}

func equalStrings(a, b []string) bool {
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

func printableASCII(b []byte) bool {
	for _, c := range b {
		if c < 0x20 || c > 0x7e {
			return false
		}
	}
	return true
}

// Prefer the modem's own readback via the direct AT socket. Keep the framed
// NVRAM decoder as an availability fallback, never as a writer.
func readRunningWhitelist(cfg Config) ([]string, error) {
	text, atErr := detailATOverSSH(cfg, "AT+ECACOMB=0,0")
	if atErr == nil {
		return decodeATWhitelist(text)
	}
	raw, err := devRead(cfg, wlDevLTEH)
	if err != nil {
		return nil, fmt.Errorf("AT read failed (%v); NVRAM fallback: %w", atErr, err)
	}
	return decodeRunningWhitelist(raw)
}

func decodeATWhitelist(raw string) ([]string, error) { return mtkphy.ParseECACOMB(raw) }

// Reviewed P35/P38 builds have two framed 4034-byte records. Refuse ambiguous SIM records rather
// than claiming application against an unverified PS-to-SIM mapping.
func decodeRunningWhitelist(raw []byte) ([]string, error) {
	if len(raw) != 8308 || string(raw[:8]) != "LID\x00003\x00" || binary.LittleEndian.Uint32(raw[8:]) != 60938 || binary.LittleEndian.Uint32(raw[12:]) != 2 || binary.LittleEndian.Uint32(raw[16:]) != 4034 {
		return nil, errors.New("unexpected MC7510 LTEH_003 NVRAM layout")
	}
	field := raw[160 : 160+wlFieldArrayBytes]
	other := raw[4234 : 4234+wlFieldArrayBytes]
	if !bytes.Equal(field, other) && len(bytes.Trim(other, "\x00")) != 0 {
		return nil, errors.New("LTEH_003 SIM records differ; active record mapping must be established before verification")
	}
	end := bytes.IndexByte(field, 0)
	if end < 0 {
		return nil, errors.New("unterminated LTEH_003 whitelist")
	}
	field = field[:end]
	if !printableASCII(field) {
		return nil, errors.New("LTEH_003 whitelist is not ASCII")
	}
	text := strings.TrimSpace(string(field))
	if text == "" {
		return []string{}, nil
	}
	return strings.Split(text, ";"), nil
}

func liveState(cfg Config) (LiveState, error) {
	var st LiveState
	sbpid, err := activeProfile(cfg)
	if err != nil {
		return st, err
	}
	q909, err := wlAT(cfg, wlAT909Query)
	if err != nil {
		return st, err
	}
	enabled, err := feature909On(q909)
	if err != nil {
		return st, err
	}
	ecasw, err := wlAT(cfg, "AT+ECASW?")
	if err != nil {
		return st, err
	}
	combos, err := readRunningWhitelist(cfg)
	if err != nil {
		return st, err
	}
	path, _ := packagePath(sbpid)
	raw, err := readOptionalPackage(cfg, path)
	if err != nil {
		return st, err
	}
	pkg := PackageInfo{Combinations: []string{}}
	kind := "none"
	stockWithoutWhitelist := false
	if len(raw) > 0 {
		pkg, err = validatePackage(raw)
		kind = "whitelist"
		if err != nil {
			// A valid stock settings package with no whitelist target is not
			// a failed whitelist. Keep it intact and report actual radio state.
			stockWithoutWhitelist, err = packageWithoutWhitelist(raw)
			if err == nil && !stockWithoutWhitelist {
				err = errors.New("stock package includes a whitelist target; its running application cannot be verified")
			}
			if err == nil {
				kind = "stock-settings"
				pkg = PackageInfo{Combinations: []string{}}
			}
		}
	}
	if err != nil {
		return st, fmt.Errorf("on-disk package %s: %w", path, err)
	}
	if err := assertProfile(cfg, sbpid); err != nil {
		return st, err
	}
	sameProfile := pkg.SBPID != nil && *pkg.SBPID == sbpid
	state := "off"
	if enabled {
		state = "on"
	}
	return LiveState{
		ActiveSBPID: sbpid, Feature909: state, ECASW: ecasw, Combos: combos,
		RunningCombos: len(combos), OndiskPackageCombos: pkg.ComboCount, PackageSBPID: pkg.SBPID,
		PackageSHA256:  pkg.SHA256,
		PackageKind:    kind,
		MatchesPackage: kind != "stock-settings" && equalStrings(combos, pkg.Combinations),
		Cleared:        !enabled && len(combos) == 0 && (len(raw) == 0 || stockWithoutWhitelist || (sameProfile && pkg.ClearBytes == wlFieldArrayBytes)),
		Applied:        enabled && len(combos) > 0 && sameProfile && equalStrings(combos, pkg.Combinations),
	}, nil
}

func waitOnline(cfg Config, timeout time.Duration) bool {
	deadline := time.Now().Add(timeout)
	for time.Now().Before(deadline) {
		if _, err := wlAT(cfg, "AT+ESBP?"); err == nil {
			return true
		}
		time.Sleep(5 * time.Second)
	}
	return false
}

// ---------------------------------------------------------------- deploy

type DeployOptions struct {
	Yes, Reboot, Verify, No909, Retarget, AllowEmpty, Disable909 bool
	BackupDir                                                    string
}

type deployBefore struct {
	PackageExisted bool   `json:"package_existed"`
	ActiveSBPID    int    `json:"active_sbpid"`
	Feature909     string `json:"feature_909"`
	ECASW          string `json:"ecasw"`
	Whitelist      string `json:"whitelist"`
	Registration   string `json:"registration"`
	Operator       string `json:"operator"`
}

type DeployReport struct {
	Mode           string     `json:"mode"`
	ActiveSBPID    int        `json:"active_sbpid"`
	Operator       string     `json:"operator"`
	SourceSBPID    *int       `json:"source_sbpid"`
	Destination    string     `json:"destination"`
	Backup         string     `json:"backup"`
	Combos         int        `json:"combos"`
	Size           SizeReport `json:"size"`
	SHA256         string     `json:"sha256"`
	Result         string     `json:"result"`
	DeviceBackup   string     `json:"device_backup,omitempty"`
	LastCheckError string     `json:"last_check_error,omitempty"`
	PostBoot       *LiveState `json:"post_boot,omitempty"`
}

// dataDir is where the CLI and GUI keep packages and backups.
func dataDir() string {
	// SuperConsole local patch 3: the on-device engine shares the console's
	// data directory (packages, scans) instead of a desktop home path.
	if dir := os.Getenv("MC7510_DATA_DIR"); dir != "" {
		return dir
	}
	home, err := os.UserHomeDir()
	if err != nil {
		return "."
	}
	return filepath.Join(home, "Documents", "Modem Control", "mc7510")
}

func wlStamp() string {
	t := time.Now().UTC()
	return t.Format("20060102T150405") + fmt.Sprintf("%06dZ", t.Nanosecond()/1000)
}

// wlDeploy installs a validated package on the live modem. Dry-run unless
// opts.Yes. emit is called with the report at every milestone.
func wlDeploy(cfg Config, source []byte, opts DeployOptions, emit func(DeployReport)) (DeployReport, error) {
	var report DeployReport
	if opts.Verify && !opts.Reboot {
		return report, errors.New("--verify requires --reboot")
	}
	if opts.Disable909 && opts.No909 {
		return report, errors.New("--disable-909 and --no-909 are mutually exclusive")
	}
	info, err := validatePackage(source)
	if err != nil {
		return report, err
	}
	if len(info.Combinations) == 0 && !(opts.AllowEmpty && info.ClearBytes == wlFieldArrayBytes) {
		return report, errors.New("empty whitelist requires a full 2016-byte zero package and --allow-empty")
	}
	// Feature 909 on with an empty list broke LTE/NSA attach (2026-10-10).
	if len(info.Combinations) == 0 && !opts.Disable909 {
		return report, errors.New("an empty whitelist must not be deployed with feature 909 on; add --disable-909")
	}
	sbpid, err := activeProfile(cfg)
	if err != nil {
		return report, err
	}
	path, _ := packagePath(sbpid)
	original, err := readOptionalPackage(cfg, path)
	if err != nil {
		return report, err
	}
	// Never replace a stock package carrying unrelated settings.
	if len(original) > 0 {
		if _, err := validatePackage(original); err != nil {
			return report, fmt.Errorf("refusing to replace a non-whitelist package at %s: %w", path, err)
		}
	}
	_, header, err := pullHeader(cfg)
	if err != nil {
		return report, err
	}
	if (info.SBPID == nil || *info.SBPID != sbpid) && !opts.Retarget {
		src := "none"
		if info.SBPID != nil {
			src = strconv.Itoa(*info.SBPID)
		}
		return report, fmt.Errorf("package targets SBPID %s, active is %d; use --retarget to rebuild explicitly", src, sbpid)
	}
	var pkg []byte
	if opts.Retarget {
		if info.ClearBytes == wlFieldArrayBytes {
			pkg, err = buildClearPackage(header, sbpid)
		} else {
			pkg, err = buildPackage(strings.Join(info.Combinations, ";"), header, sbpid)
		}
		if err != nil {
			return report, err
		}
	} else {
		if !samePackageVersion(source, header) {
			return report, errors.New("firmware header mismatch; rebuild with --retarget")
		}
		pkg = source
	}
	newInfo, err := validatePackage(pkg)
	if err != nil {
		return report, err
	}
	var before deployBefore
	before.ActiveSBPID = sbpid
	for _, q := range []struct {
		dst *string
		at  string
	}{
		{&before.Feature909, wlAT909Query}, {&before.ECASW, "AT+ECASW?"},
		{&before.Registration, "AT+CEREG?"}, {&before.Operator, "AT+COPS?"},
	} {
		if *q.dst, err = wlAT(cfg, q.at); err != nil {
			return report, err
		}
	}
	nvram, err := devRead(cfg, wlDevLTEH)
	if err != nil {
		return report, err
	}
	combos, err := decodeRunningWhitelist(nvram)
	if err != nil {
		return report, err
	}
	before.Whitelist = strings.Join(combos, ";")
	stamp := wlStamp()
	before.PackageExisted = len(original) > 0
	backup := opts.BackupDir
	if backup == "" {
		backup = filepath.Join(dataDir(), "backups", "mc7510wl-backup-"+stamp)
	}
	if err := os.MkdirAll(filepath.Dir(backup), 0o700); err != nil {
		return report, err
	}
	if err := os.Mkdir(backup, 0o700); err != nil {
		return report, err
	}
	absBackup, _ := filepath.Abs(backup)
	for name, data := range map[string][]byte{
		filepath.Base(path):           original,
		"LTEH_003.before":             nvram,
		"state.before.json":           mustJSON(before),
		"package.to-install.mcfopota": pkg,
	} {
		if err := os.WriteFile(filepath.Join(backup, name), data, 0o600); err != nil {
			return report, err
		}
	}
	mode := "dry-run"
	if opts.Yes {
		mode = "LIVE"
	}
	report = DeployReport{
		Mode: mode, ActiveSBPID: sbpid, Operator: operatorName(sbpid), SourceSBPID: info.SBPID,
		Destination: path, Backup: absBackup, Combos: newInfo.ComboCount, Size: newInfo.Size, SHA256: newInfo.SHA256,
	}
	save := func(result string) {
		report.Result = result
		_ = os.WriteFile(filepath.Join(backup, "deployment.json"), mustJSON(report), 0o600)
		if emit != nil {
			emit(report)
		}
	}
	if err := assertProfile(cfg, sbpid); err != nil {
		return report, err
	}
	if !opts.Yes {
		save("DRY-RUN")
		return report, nil
	}
	// Disable the feature before staging a clear package, so an interrupted
	// deployment cannot leave an enabled empty whitelist ready for reboot.
	if opts.Disable909 {
		if _, err := wlAT(cfg, fmt.Sprintf(`AT+ESBP=5,"%s",0`, wlFeature909)); err != nil {
			return report, err
		}
	}
	save("PREPARED")
	tmp := path + ".mc7510wl-" + stamp
	remoteBackup := "/mnt/vendor/mdota2/wl-backup-" + stamp
	q := shellQuote
	if _, err := sshExec(cfg, fmt.Sprintf("test ! -e %s && (set -C; cat > %s)", q(tmp), q(tmp)), pkg, 60*time.Second, true); err != nil {
		return report, err
	}
	if got, err := devRead(cfg, tmp); err != nil || !bytes.Equal(got, pkg) {
		return report, errors.New("uploaded bytes mismatch")
	}
	if err := assertProfile(cfg, sbpid); err != nil {
		return report, err
	}
	if got, err := readOptionalPackage(cfg, path); err != nil || !bytes.Equal(got, original) {
		return report, errors.New("destination changed since backup")
	}
	if _, err := sshExec(cfg, fmt.Sprintf("set -eu; mkdir %s; if test -e %s; then cp -p %s %s/; fi; cp -p %s %s/; chown 1000:1000 %s; chmod 644 %s; mv %s %s; sync",
		q(remoteBackup), q(path), q(path), q(remoteBackup), q(wlDevLTEH), q(remoteBackup), q(tmp), q(tmp), q(tmp), q(path)),
		nil, 30*time.Second, true); err != nil {
		return report, err
	}
	if got, err := devRead(cfg, path); err != nil || !bytes.Equal(got, pkg) {
		return report, errors.New("installed bytes mismatch")
	}
	report.DeviceBackup = remoteBackup
	if err := assertProfile(cfg, sbpid); err != nil {
		return report, err
	}
	if opts.Disable909 || !opts.No909 {
		desired := 1
		if opts.Disable909 {
			desired = 0
		}
		if _, err := wlAT(cfg, fmt.Sprintf(`AT+ESBP=5,"%s",%d`, wlFeature909, desired)); err != nil {
			return report, err
		}
		text, err := wlAT(cfg, wlAT909Query)
		if err != nil {
			return report, err
		}
		if on, err := feature909On(text); err != nil || on != (desired == 1) {
			return report, errors.New("feature 909 did not reach requested state")
		}
	}
	save("STAGED")
	if !opts.Reboot {
		return report, nil
	}
	oldBoot, err := devRead(cfg, "/proc/sys/kernel/random/boot_id")
	if err != nil {
		return report, err
	}
	_, _ = sshExec(cfg, "reboot", nil, 30*time.Second, false)
	save("REBOOT-REQUESTED")
	if !opts.Verify {
		return report, nil
	}
	expectCleared := opts.Disable909 && len(newInfo.Combinations) == 0
	ok := func(st *LiveState) bool {
		if st == nil || st.ActiveSBPID != sbpid {
			return false
		}
		good := st.Applied
		if expectCleared {
			good = st.Cleared
		}
		return good && equalStrings(st.Combos, newInfo.Combinations) && st.PackageSHA256 == newInfo.SHA256
	}
	var state *LiveState
	deadline := time.Now().Add(240 * time.Second)
	for time.Now().Before(deadline) {
		time.Sleep(6 * time.Second)
		boot, err := devRead(cfg, "/proc/sys/kernel/random/boot_id")
		if err != nil {
			report.LastCheckError = err.Error()
			continue
		}
		if bytes.Equal(bytes.TrimSpace(boot), bytes.TrimSpace(oldBoot)) {
			continue
		}
		st, err := liveState(cfg)
		if err != nil {
			report.LastCheckError = err.Error()
			continue
		}
		state = &st
		if st.ActiveSBPID != sbpid {
			report.LastCheckError = "operator profile changed after reboot"
			continue
		}
		if ok(state) {
			break
		}
	}
	report.PostBoot = state
	if ok(state) {
		if expectCleared {
			save("CLEARED")
		} else {
			save("APPLIED")
		}
		return report, nil
	}
	save("NOT-VERIFIED")
	return report, errors.New("package staged, but exact post-boot application was not verified; " +
		"inspect deployment.json and the live readback before retrying")
}

// wlSelftest checks a local codec round-trip using the active profile's live
// template. It does not deploy a package or claim a live payload round-trip.
func wlSelftest(cfg Config) (int, error) {
	sbpid, header, err := pullHeader(cfg)
	if err != nil {
		return 0, err
	}
	blob, err := buildPackage("1AA-3A-7A-010", header, sbpid)
	if err != nil {
		return sbpid, err
	}
	info, err := validatePackage(blob)
	if err != nil {
		return sbpid, err
	}
	if info.SBPID == nil || *info.SBPID != sbpid || !equalStrings(info.Combinations, []string{"1AA-3A-7A-010"}) {
		return sbpid, errors.New("MC7510 codec round-trip mismatch")
	}
	return sbpid, nil
}
