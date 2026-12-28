package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"maps"
	"os"
	"path"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
)

const heritage = "../heritage/device/"

// The start-up files of the OpenWrt root: where each goes, its mode and its source.
var startUp = []struct {
	name   string
	mode   int64
	source string
}{
	{"sbin/procd", 0o755, "mc7510-boot-handoff/procd-wrapper.sh"},
	{"sbin/ubusd", 0o755, "mc7510-boot-handoff/ubusd-wrapper.sh"},
	{"etc/init.d/network", 0o755, "mc7510-network-owner/vendor-init-fence.sh"},
	{"etc/init.d/dnsmasq", 0o755, "mc7510-network-owner/vendor-init-fence.sh"},
	{"etc/init.d/firewall", 0o755, "mc7510-network-owner/vendor-init-fence.sh"},
	{"etc/init.d/superconsole-network", 0o755, "mc7510-network-owner/superconsole-network"},
	{"etc/init.d/superconsole-shutdown", 0o755, "mc7510-network-owner/superconsole-shutdown"},
	{"etc/init.d/zz_ow25_bootstrap_done", 0o755, "mc7510-network-owner/vendor-bootstrap-done"},
	{"etc/init.d/superconsole25", 0o755, "mc7510-superconsole25/superconsole25"},
	{"ow25/boot-preference.sh", 0o644, "mc7510-network-owner/boot-preference.sh"},
	{"ow25/bootstrap-dhcp.sh", 0o644, "mc7510-network-owner/bootstrap-dhcp.sh"},
	{"ow25/network-boot-health.sh", 0o644, "mc7510-network-owner/boot-health.sh"},
	{"ow25/network-boot-launch.sh", 0o644, "mc7510-network-owner/boot-launch.sh"},
	{"ow25/root-code-app-launch.sh", 0o644, "mc7510-root-code/app-launch.sh"},
	{"ow25/root-code.sh", 0o644, "mc7510-root-code/root-code.sh"},
	{"ow25/root-source.sh", 0o644, "mc7510-root-code/source.sh"},
}

var startLinks = map[string]string{
	"K01superconsole-shutdown": "superconsole-shutdown", "K10superconsole25": "superconsole25",
	"K11superconsole-network": "superconsole-network", "S98superconsole-network": "superconsole-network",
	"S99superconsole25": "superconsole25", "S99zz_ow25_bootstrap_done": "zz_ow25_bootstrap_done",
}

// about is the release.json inside the installer.
type about struct {
	Version  string `json:"version"`
	App      string `json:"app"`
	Owner    string `json:"owner"`
	StockApp string `json:"stock_app"`
	SpaceKB  int    `json:"space_kb"`
}

// compose returns the scripts sent first, for the checks, and the system sent after the owner agrees.
func compose(p pins) (scripts, system []file, a about, err error) {
	tars := map[string][]file{}
	for name, in := range map[string]input{"app": p.App, "stock": p.StockApp, "runtime": p.Runtime, "squashfs": p.Squashfs} {
		data, err := load(in)
		if err != nil {
			return nil, nil, a, err
		}
		if tars[name], err = readTar(data); err != nil {
			return nil, nil, a, fmt.Errorf("%s: %w", in.Name, err)
		}
	}
	a.Version = p.Version

	app := tars["app"]
	a.App = strings.TrimSuffix(p.App.Name, ".tar")
	appManifest, err := checkManifest(app)
	if err != nil {
		return nil, nil, a, fmt.Errorf("%s: %w", p.App.Name, err)
	}
	if m := appName.FindStringSubmatch(p.App.Name); m == nil || !strings.HasPrefix(appManifest, m[1]) {
		return nil, nil, a, fmt.Errorf("%s does not have the content its name says", p.App.Name)
	}
	archive, err := find(app, "matched-owner/owner.tar")
	if err != nil {
		return nil, nil, a, err
	}
	owner, err := readTar(archive)
	if err != nil {
		return nil, nil, a, err
	}
	ownerManifest, err := checkManifest(owner)
	if err != nil {
		return nil, nil, a, fmt.Errorf("network owner: %w", err)
	}
	expected, err := find(app, "matched-owner/MANIFEST-SHA256")
	if err != nil || strings.TrimSpace(string(expected)) != ownerManifest {
		return nil, nil, a, fmt.Errorf("the network owner is not the one the app names")
	}
	version, err := find(owner, "VERSION")
	if err != nil {
		return nil, nil, a, err
	}
	a.Owner = strings.TrimSpace(string(version))
	// Before 0.5.2 the owner needed settings and an enrolment made for one particular modem.
	if _, err := find(owner, "first-config.sh"); err != nil {
		return nil, nil, a, fmt.Errorf("network owner %s cannot start on a new modem", a.Owner)
	}

	build, err := find(tars["stock"], "build.json")
	if err != nil {
		return nil, nil, a, err
	}
	var stock struct{ ID string }
	if err := json.Unmarshal(build, &stock); err != nil || stock.ID == "" {
		return nil, nil, a, fmt.Errorf("%s has no version", p.StockApp.Name)
	}
	a.StockApp = stock.ID
	listed, err := find(tars["stock"], "payload.sha256")
	if err != nil || !sameLines(listed, sums("payload/", tars["stock"])) {
		return nil, nil, a, fmt.Errorf("%s is not complete", p.StockApp.Name)
	}

	openwrt := []file{{name: "etc", mode: 0o755, dir: true}, {name: "etc/init.d", mode: 0o755, dir: true}, {name: "etc/rc.d", mode: 0o755, dir: true}, {name: "sbin", mode: 0o755, dir: true}, {name: "ow25", mode: 0o755, dir: true}}
	for _, s := range startUp {
		data, err := os.ReadFile(filepath.FromSlash(heritage + s.source))
		if err != nil {
			return nil, nil, a, err
		}
		openwrt = append(openwrt, file{name: s.name, mode: s.mode, data: data})
	}
	for _, name := range slices.Sorted(maps.Keys(startLinks)) {
		openwrt = append(openwrt, file{name: "etc/rc.d/" + name, mode: 0o777, link: "../init.d/" + startLinks[name]})
	}
	for _, f := range tars["runtime"] {
		if !strings.HasPrefix(f.name, "ow25/") {
			return nil, nil, a, fmt.Errorf("%s has %s outside ow25", p.Runtime.Name, f.name)
		}
		openwrt = append(openwrt, f)
	}
	profile, _ := json.MarshalIndent(map[string]any{"schema": 1, "version": "installer-" + a.Version, "app": a.App,
		"app_manifest_sha256": appManifest, "owner": a.Owner, "owner_manifest_sha256": ownerManifest}, "", "  ")
	const code = "ow25/consolidated"
	openwrt = append(openwrt, file{name: code, mode: 0o755, dir: true},
		file{name: code + "/APP", mode: 0o644, data: []byte(a.App + "\n")},
		file{name: code + "/OWNER", mode: 0o644, data: []byte(a.Owner + "\n")},
		file{name: code + "/PROFILE.json", mode: 0o644, data: append(profile, '\n')})
	openwrt = append(openwrt, under(code+"/app", app)...)
	openwrt = append(openwrt, under(code+"/owner", owner)...)
	seen := map[string]bool{}
	for _, f := range openwrt {
		if seen[f.name] {
			return nil, nil, a, fmt.Errorf("%s comes from two places", f.name)
		}
		seen[f.name] = true
	}

	system = under("openwrt", openwrt)
	system = append(system, file{name: "openwrt.sha256", mode: 0o644, data: sums("openwrt/", system)})
	system = append(system, under("squashfs", tars["squashfs"])...)
	system = append(system, under("stock-app", tars["stock"])...)
	size := 0
	for _, f := range system {
		size += len(f.data)
	}
	// The unpacked files, the image made from them and the packing program's own memory.
	a.SpaceKB = size/1024 + 448*1024
	system = append(system, file{name: "SHA256SUMS", mode: 0o644, data: sums("", system)})

	for _, source := range []string{"modem/modem.sh", "modem/edit-root.lua", heritage + "mc7510-network-owner/boot-preference.sh"} {
		data, err := os.ReadFile(filepath.FromSlash(source))
		if err != nil {
			return nil, nil, a, err
		}
		scripts = append(scripts, file{name: path.Base(source), mode: 0o644, data: data})
	}
	return scripts, system, a, nil
}

// checkManifest compares a release with its own MANIFEST, member by member, and returns the
// manifest's hash.
func checkManifest(files []file) (string, error) {
	data, err := find(files, "MANIFEST")
	if err != nil {
		return "", err
	}
	var rows []struct {
		Path, Kind, SHA256, Target string
		Mode                       int64
	}
	if err := json.Unmarshal(data, &rows); err != nil {
		return "", err
	}
	have := map[string]file{}
	for _, f := range files {
		if f.name != "MANIFEST" {
			have[f.name] = f
		}
	}
	if len(rows) != len(have) {
		return "", fmt.Errorf("%d files, but its manifest lists %d", len(have), len(rows))
	}
	for _, row := range rows {
		f, ok := have[row.Path]
		switch {
		case !ok:
			return "", fmt.Errorf("%s is missing", row.Path)
		case row.Kind == "link" && f.link != "" && f.link == row.Target,
			row.Kind == "dir" && f.dir && f.mode == row.Mode,
			row.Kind == "file" && !f.dir && f.link == "" && f.mode == row.Mode && digest(f.data) == row.SHA256:
		default:
			return "", fmt.Errorf("%s differs from the manifest", row.Path)
		}
	}
	return digest(data), nil
}

func sameLines(a, b []byte) bool {
	set := func(data []byte) map[string]bool {
		lines := map[string]bool{}
		for line := range strings.Lines(string(data)) {
			lines[strings.TrimSpace(line)] = true
		}
		return lines
	}
	x, y := set(a), set(b)
	for line := range x {
		if !y[line] {
			return false
		}
	}
	return len(x) == len(y)
}

var secret = regexp.MustCompile(`-----BEGIN [A-Z ]*PRIVATE KEY-----\s+[A-Za-z0-9+/=]{40}|\$1\$[./A-Za-z0-9]{1,8}\$[./A-Za-z0-9]{22}|\$[56]\$(rounds=\d+\$)?[./A-Za-z0-9]{1,16}\$[./A-Za-z0-9]{43}`)

// The C library tests its own crypt() against hashes with these salts.
var selfTest = regexp.MustCompile(`^\$(1\$abcd0123|[56]\$rounds=1234\$abc0123456789)\$`)

// checkIdentity refuses anything of the modem the release was developed on. Values are also
// looked for without their separators and inside compressed members.
func checkIdentity(files []file, private []string) error {
	var look [][]byte
	for _, value := range private {
		look = append(look, []byte(value))
		if plain := strings.NewReplacer(":", "", "-", "").Replace(value); plain != value {
			look = append(look, []byte(plain), []byte(strings.ReplaceAll(value, ":", "-")))
		}
	}
	for _, f := range files {
		data := append([]byte(f.name+"\n"+f.link+"\n"), f.data...)
		for _, part := range append(expand(f.data), data) {
			lower := bytes.ToLower(part)
			for _, value := range look {
				if bytes.Contains(lower, value) {
					return fmt.Errorf("%s has a private value of the development modem", f.name)
				}
			}
			for _, found := range secret.FindAll(part, -1) {
				if !selfTest.Match(found) {
					return fmt.Errorf("%s has a private key or a password hash", f.name)
				}
			}
		}
	}
	return nil
}
