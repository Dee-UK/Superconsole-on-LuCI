package y5

// Y5 CA-combination whitelist: detect the active SBP profile; expand, validate,
// build and deploy native-v3 OPOTA whitelist packages (Go port of y5wl.py).
// Package validation proves structure, not modem/runtime compatibility.

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"time"

	"modemctl/mtkca"
	"modemctl/providers/mtkendc"
)

const (
	wlMagic           = "TLV-OTA\x00"
	wlGID             = 0x409
	wlFieldArrayBytes = 2016
	wlDevLTEH         = "/mnt/vendor/nvdata/md/NVRAM/NVD_DATA/LTEH_003"
	wlFeature909      = "SBP_CONFIG_CA_COMB_BY_SBPID"
	wlAT909Query      = `AT+ESBP=7,"` + wlFeature909 + `"`
	wlATWhitelist     = "AT+ECACOMB=0,0"
	wlScope           = "Structure and grammar only; runtime application requires live verification."
)

var (
	wlKnownBands = map[int]bool{1: true, 3: true, 7: true, 8: true, 20: true, 28: true, 32: true, 38: true, 40: true, 41: true}
	// Known operator profiles (SBPID → operator), for display only.
	wlOperatorNames = map[int]string{11: "Three UK", 15: "O2 UK"}

	reOperatorTag = regexp.MustCompile(`^(0|[1-9][0-9]*)_NA_NA$`)
	reIndexField  = regexp.MustCompile(`^(0|[1-9][0-9]*)\$$`)
	reATOK        = regexp.MustCompile(`(?m)^OK\s*$`)
	reESBPActive  = regexp.MustCompile(`(?m)^\+ESBP:\s*0\s*,\s*(\d+)\s*,`)
	reESBPFlag    = regexp.MustCompile(`(?m)^\+ESBP:\s*([01])\s*$`)
	reECACOMB     = regexp.MustCompile(`\+ECACOMB:\s*"([^"]*)"`)
)

var wlExpected20 = strings.Split(
	"1AA-3A-7A-8A;1A-3AA-7A-8A;1A-3A-7AA-8A;1A-3A-7A-8AA;1AA-3AA-7A-8A;1AA-3A-7AA-8A;"+
		"1AA-3A-7A-8AA;1A-3AA-7AA-8A;1A-3AA-7A-8AA;1A-3A-7AA-8AA;1AA-3A-7A-20A;1A-3AA-7A-20A;"+
		"1A-3A-7AA-20A;1A-3A-7A-20AA;1AA-3AA-7A-20A;1AA-3A-7AA-20A;1AA-3A-7A-20AA;1A-3AA-7AA-20A;"+
		"1A-3AA-7A-20AA;1A-3A-7AA-20AA", ";")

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
	return mtkca.ExpandList(combos, maxul, minul)
}

func checkWhitelist(combos []string, strictBands bool) (string, []string, error) {
	return mtkca.Check(combos, strictBands, wlFieldArrayBytes, wlKnownBands, "Y5")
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

// ---------------------------------------------------------------- package format

func packagePath(sbpid int) (string, error) {
	if sbpid < 0 || sbpid > 65535 {
		return "", errors.New("invalid SBPID")
	}
	return fmt.Sprintf("/mnt/vendor/mdota2/MTK_OPOTA_SBPID_%d.mcfopota", sbpid), nil
}

type HeaderInfo struct {
	ItemCount     int    `json:"item_count"`
	HeaderField24 uint32 `json:"header_field_24"`
	Firmware      string `json:"firmware"`
}

func wordSum(b []byte) uint32 {
	var s uint32
	for i := 0; i+4 <= len(b); i += 4 {
		s += binary.LittleEndian.Uint32(b[i:])
	}
	return s
}

func wlHeaderInfo(b []byte, complete bool) (HeaderInfo, error) {
	le := binary.LittleEndian
	if len(b) < 100 {
		return HeaderInfo{}, errors.New("truncated header")
	}
	if le.Uint16(b) != 3 || le.Uint16(b[2:]) != 100 {
		return HeaderInfo{}, errors.New("not a native-v3 100-byte header")
	}
	if string(b[4:12]) != wlMagic {
		return HeaderInfo{}, errors.New("bad magic")
	}
	if complete {
		if len(b)%4 != 0 {
			return HeaderInfo{}, errors.New("file alignment")
		}
		if int(le.Uint32(b[20:])) != len(b) {
			return HeaderInfo{}, errors.New("total size mismatch")
		}
		if wordSum(b) != 0 {
			return HeaderInfo{}, errors.New("checksum mismatch")
		}
	}
	fw := bytes.TrimRight(b[40:100], "\x00")
	if !isASCII(fw) {
		return HeaderInfo{}, errors.New("firmware string is not ASCII")
	}
	return HeaderInfo{ItemCount: int(le.Uint16(b[16:])), HeaderField24: le.Uint32(b[24:]), Firmware: string(fw)}, nil
}

func wlEntry(index int, ch byte, sbpid int) []byte {
	tag := []byte(fmt.Sprintf("%d_NA_NA", sbpid))
	indexText := []byte(fmt.Sprintf("%d$", index))
	payload := append(append(append([]byte{}, tag...), indexText...), ch)
	for len(payload)%4 != 0 {
		payload = append(payload, 0)
	}
	out := make([]byte, 16, 16+len(payload))
	le := binary.LittleEndian
	le.PutUint32(out[0:], uint32(16+len(payload)))
	le.PutUint32(out[4:], wlGID)
	le.PutUint32(out[8:], uint32(len(tag)<<8|1))
	le.PutUint16(out[12:], uint16(len(indexText)))
	le.PutUint16(out[14:], 1)
	return append(out, payload...)
}

func finishPackage(blob []byte, itemCount int) []byte {
	le := binary.LittleEndian
	le.PutUint16(blob[16:], uint16(itemCount))
	le.PutUint32(blob[20:], uint32(len(blob)))
	// Offset 24 is NOT the SBPID: stock profiles 7 and 15 both contain 11.
	le.PutUint32(blob[36:], 0)
	le.PutUint32(blob[36:], -wordSum(blob))
	return blob
}

func buildPackage(whitelist string, header []byte, sbpid int) ([]byte, error) {
	if _, err := packagePath(sbpid); err != nil {
		return nil, err
	}
	if _, err := wlHeaderInfo(header, false); err != nil {
		return nil, err
	}
	combos := []string{}
	if whitelist != "" {
		combos = strings.Split(whitelist, ";")
	}
	if _, _, err := checkWhitelist(combos, false); err != nil {
		return nil, err
	}
	value := []byte(whitelist + "\x00")
	if !isASCII(value) {
		return nil, errors.New("whitelist is not ASCII")
	}
	blob := append([]byte{}, header[:100]...)
	for i, c := range value {
		blob = append(blob, wlEntry(i, c, sbpid)...)
	}
	return finishPackage(blob, len(value)), nil
}

func buildClearPackage(header []byte, sbpid int) ([]byte, error) {
	if _, err := packagePath(sbpid); err != nil {
		return nil, err
	}
	if _, err := wlHeaderInfo(header, false); err != nil {
		return nil, err
	}
	blob := append([]byte{}, header[:100]...)
	for i := 0; i < wlFieldArrayBytes; i++ {
		blob = append(blob, wlEntry(i, 0, sbpid)...)
	}
	return finishPackage(blob, wlFieldArrayBytes), nil
}

// PackageInfo is the result of an independent structural decode.
type PackageInfo struct {
	HeaderInfo
	Result       string     `json:"result"`
	SBPID        *int       `json:"sbpid"`
	Bytes        int        `json:"bytes"`
	ClearBytes   int        `json:"clear_bytes"`
	SHA256       string     `json:"sha256"`
	Combinations []string   `json:"combinations"`
	ComboCount   int        `json:"combo_count"`
	Size         SizeReport `json:"size"`
	Scope        string     `json:"scope"`
	Output       string     `json:"output,omitempty"`
	Warnings     *[]string  `json:"warnings,omitempty"`
}

func validatePackage(b []byte) (PackageInfo, error) {
	fail := func(msg string) (PackageInfo, error) { return PackageInfo{}, errors.New(msg) }
	info, err := wlHeaderInfo(b, true)
	if err != nil {
		return PackageInfo{}, err
	}
	le := binary.LittleEndian
	pos, entries := 100, 0
	chars := map[int]byte{}
	profiles := map[int]bool{}
	for pos < len(b) {
		if pos+16 > len(b) {
			return fail("truncated entry header")
		}
		ln := int(le.Uint32(b[pos:]))
		gid := le.Uint32(b[pos+4:])
		flags := le.Uint32(b[pos+8:])
		d1 := int(le.Uint16(b[pos+12:]))
		width := int(le.Uint16(b[pos+14:]))
		if !(ln >= 20 && ln%4 == 0 && pos+ln <= len(b)) {
			return fail("invalid entry length")
		}
		if gid != wlGID {
			return fail(fmt.Sprintf("unsupported GID %#x: not a whitelist-only package", gid))
		}
		taglen := int(flags >> 8)
		if !(flags&255 == 1 && taglen >= 1 && taglen <= 32 && width == 1) {
			return fail("entry flags/width")
		}
		if 16+taglen+d1+width > ln {
			return fail("entry fields exceed length")
		}
		m := reOperatorTag.FindSubmatch(b[pos+16 : pos+16+taglen])
		if m == nil {
			return fail("invalid operator tag")
		}
		sbpid, err := strconv.Atoi(string(m[1]))
		if err != nil {
			return fail("invalid SBPID")
		}
		if _, err := packagePath(sbpid); err != nil {
			return PackageInfo{}, err
		}
		profiles[sbpid] = true
		field := pos + 16 + taglen
		mi := reIndexField.FindSubmatch(b[field : field+d1])
		if mi == nil {
			return fail("bad index")
		}
		i, err := strconv.Atoi(string(mi[1]))
		if err != nil || i >= wlFieldArrayBytes {
			return fail("out-of-range or duplicate index")
		}
		if _, dup := chars[i]; dup {
			return fail("out-of-range or duplicate index")
		}
		chars[i] = b[field+d1]
		for _, x := range b[field+d1+1 : pos+ln] {
			if x != 0 {
				return fail("nonzero entry padding")
			}
		}
		entries++
		pos += ln
	}
	if entries != info.ItemCount {
		return fail("entry count mismatch")
	}
	if len(profiles) > 1 {
		return fail("mixed operator tags")
	}
	for i := 0; i < entries; i++ {
		if _, ok := chars[i]; !ok {
			return fail("non-contiguous indices")
		}
	}
	clearBytes := 0
	combos := []string{}
	if entries > 0 {
		value := make([]byte, entries)
		allZero := true
		for i := range value {
			value[i] = chars[i]
			if value[i] != 0 {
				allZero = false
			}
		}
		text := ""
		if allZero {
			clearBytes = len(value)
			if clearBytes != 1 && clearBytes != wlFieldArrayBytes {
				return fail("partial field clear is not supported")
			}
		} else {
			if value[len(value)-1] != 0 || bytes.IndexByte(value[:len(value)-1], 0) >= 0 {
				return fail("invalid NUL termination")
			}
			if !isASCII(value) {
				return fail("whitelist is not ASCII")
			}
			text = string(value[:len(value)-1])
		}
		if text != "" {
			combos = strings.Split(text, ";")
		}
		if _, _, err := checkWhitelist(combos, false); err != nil {
			return PackageInfo{}, err
		}
	}
	var sbpid *int
	for p := range profiles {
		p := p
		sbpid = &p
	}
	sum := sha256.Sum256(b)
	return PackageInfo{
		HeaderInfo: info, Result: "PASS", SBPID: sbpid, Bytes: len(b), ClearBytes: clearBytes,
		SHA256: hex.EncodeToString(sum[:]), Combinations: combos, ComboCount: len(combos),
		Size: wlSizeReport(combos), Scope: wlScope,
	}, nil
}

// ---------------------------------------------------------------- device access

// sshExec runs a shell command line on the modem with optional stdin, returning
// raw (binary-safe) stdout. The transport decides whether that is an SSH remote
// shell (desktop) or a local shell (on-device); see transport.go.
func sshExec(cfg Config, remote string, stdin []byte, timeout time.Duration, check bool) ([]byte, error) {
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	return runCaptured(ctx, tp.shell(ctx, cfg, remote), stdin, timeout, check)
}

func devRead(cfg Config, path string) ([]byte, error) {
	return runExec(cfg, "cat", []string{path}, nil, 30*time.Second, true)
}

// wlAT runs an AT command via the ATCI socket and requires a final OK with no ERROR
// (the AT transport can complete with +CME ERROR).
func wlAT(cfg Config, command string) (string, error) {
	out, err := sshAT(cfg, command)
	if err != nil {
		return "", err
	}
	text := strings.TrimSpace(string(out))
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

func pullHeader(cfg Config) (int, []byte, error) {
	sbpid, err := activeProfile(cfg)
	if err != nil {
		return 0, nil, err
	}
	path, _ := packagePath(sbpid)
	data, err := devRead(cfg, path)
	if err != nil {
		return 0, nil, err
	}
	if _, err := wlHeaderInfo(data, true); err != nil {
		return 0, nil, err
	}
	if err := assertProfile(cfg, sbpid); err != nil {
		return 0, nil, err
	}
	return sbpid, data[:100], nil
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
	wl, err := wlAT(cfg, wlATWhitelist)
	if err != nil {
		return st, err
	}
	m := reECACOMB.FindStringSubmatch(wl)
	if m == nil {
		return st, errors.New("cannot parse live whitelist")
	}
	text := strings.NewReplacer("\r", "", "\n", "").Replace(m[1])
	combos := []string{}
	if text != "" {
		combos = strings.Split(text, ";")
	}
	path, _ := packagePath(sbpid)
	raw, err := devRead(cfg, path)
	if err != nil {
		return st, err
	}
	pkg, err := validatePackage(raw)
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
		MatchesPackage: equalStrings(combos, pkg.Combinations),
		Cleared:        !enabled && len(combos) == 0 && sameProfile && pkg.ClearBytes == wlFieldArrayBytes && len(pkg.Combinations) == 0,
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
	ActiveSBPID  int    `json:"active_sbpid"`
	Feature909   string `json:"feature_909"`
	ECASW        string `json:"ecasw"`
	Whitelist    string `json:"whitelist"`
	Registration string `json:"registration"`
	Operator     string `json:"operator"`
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
// deviceDataDir, when set by the on-device console (OpenLocal), overrides the
// desktop ~/Documents/y5ctl location so scans, packages and other driver writes
// land on the roomy /data partition rather than the small root overlay.
var deviceDataDir string

func dataDir() string {
	if deviceDataDir != "" {
		return deviceDataDir
	}
	home, err := os.UserHomeDir()
	if err != nil {
		return "."
	}
	return filepath.Join(home, "Documents", "y5ctl")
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
	if len(info.Combinations) == 0 && !opts.Disable909 && !opts.No909 {
		return report, errors.New("an empty whitelist must not be deployed with feature 909 on; add --disable-909")
	}
	sbpid, err := activeProfile(cfg)
	if err != nil {
		return report, err
	}
	path, _ := packagePath(sbpid)
	original, err := devRead(cfg, path)
	if err != nil {
		return report, err
	}
	if _, err := wlHeaderInfo(original, true); err != nil {
		return report, fmt.Errorf("live package %s: %w", path, err)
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
			pkg, err = buildClearPackage(original[:100], sbpid)
		} else {
			pkg, err = buildPackage(strings.Join(info.Combinations, ";"), original[:100], sbpid)
		}
		if err != nil {
			return report, err
		}
	} else {
		if !bytes.Equal(source[40:100], original[40:100]) {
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
		{&before.Feature909, wlAT909Query}, {&before.ECASW, "AT+ECASW?"}, {&before.Whitelist, wlATWhitelist},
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
	stamp := wlStamp()
	backup := opts.BackupDir
	if backup == "" {
		backup = filepath.Join(dataDir(), "backups", "y5wl-backup-"+stamp)
	}
	if err := os.MkdirAll(filepath.Dir(backup), 0o755); err != nil {
		return report, err
	}
	if err := os.Mkdir(backup, 0o755); err != nil {
		return report, err
	}
	absBackup, _ := filepath.Abs(backup)
	for name, data := range map[string][]byte{
		filepath.Base(path):           original,
		"LTEH_003.before":             nvram,
		"state.before.json":           mustJSON(before),
		"package.to-install.mcfopota": pkg,
	} {
		if err := os.WriteFile(filepath.Join(backup, name), data, 0o644); err != nil {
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
		_ = os.WriteFile(filepath.Join(backup, "deployment.json"), mustJSON(report), 0o644)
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
	save("PREPARED")
	tmp := path + ".y5wl-" + stamp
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
	if got, err := devRead(cfg, path); err != nil || !bytes.Equal(got, original) {
		return report, errors.New("destination changed since backup")
	}
	if _, err := sshExec(cfg, fmt.Sprintf("set -eu; mkdir %s; cp -p %s %s/; cp -p %s %s/; chown 1000:1000 %s; chmod 644 %s; mv %s %s; sync",
		q(remoteBackup), q(path), q(remoteBackup), q(wlDevLTEH), q(remoteBackup), q(tmp), q(tmp), q(tmp), q(path)),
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
		"the modem sometimes needs a second reboot to apply — inspect deployment.json")
}

// wlSelftest checks the expander and a byte-identical round-trip of the
// active profile's live package.
func wlSelftest(cfg Config) (int, error) {
	got, err := expandList([]string{"1-3-7-8", "1-3-7-20"}, 2, 1)
	if err != nil || !equalStrings(got, wlExpected20) {
		return 0, errors.New("expander regression")
	}
	sbpid, err := activeProfile(cfg)
	if err != nil {
		return 0, err
	}
	path, _ := packagePath(sbpid)
	ref, err := devRead(cfg, path)
	if err != nil {
		return sbpid, err
	}
	info, err := validatePackage(ref)
	if err != nil {
		return sbpid, err
	}
	if info.SBPID == nil || *info.SBPID != sbpid {
		return sbpid, errors.New("no active-profile whitelist package to round-trip")
	}
	rebuilt, err := buildPackage(strings.Join(info.Combinations, ";"), ref[:100], sbpid)
	if err != nil || !bytes.Equal(rebuilt, ref) {
		return sbpid, errors.New("round-trip mismatch")
	}
	return sbpid, nil
}

// finishVerify sets Result: APPLIED / CLEARED / NOT-APPLIED (package on disk
// for this profile but not running — reboot once more) / NOT-VERIFIED.
func finishVerify(st *LiveState, matches bool) {
	switch {
	case (st.Applied || st.Cleared) && matches:
		if st.Cleared {
			st.Result = "CLEARED"
		} else {
			st.Result = "APPLIED"
		}
	case st.PackageSBPID != nil && *st.PackageSBPID == st.ActiveSBPID && st.OndiskPackageCombos > 0 && st.RunningCombos == 0:
		st.Result = "NOT-APPLIED"
	default:
		st.Result = "NOT-VERIFIED"
	}
}

// NativeEnforcement uses the ATCI transport under the console's inherited locks.
func NativeEnforcement() mtkendc.Exchange {
	return func(cmd string) (string, error) { return sshAT(Config{}, cmd) }
}
