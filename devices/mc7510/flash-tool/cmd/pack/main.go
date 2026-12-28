// Command pack builds a new version of the MC7510 installer: it takes an app release (and, when
// that changed, the app for ZTE's side), checks every file, and writes one installer per system
// into dist/. Run it through pack.sh, from the flash-tool folder.
package main

import (
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"
)

// pins is release.json: the version and the exact files it is made of.
type pins struct {
	Version  string `json:"version"`
	App      input  `json:"app"`
	StockApp input  `json:"stock_app"`
	Runtime  input  `json:"openwrt_runtime"`
	Squashfs input  `json:"squashfs_tools"`
}

type input struct {
	Name   string `json:"name"`
	SHA256 string `json:"sha256"`
}

func main() {
	app := flag.String("app", "", "new app release: the release tar, or a bundle or folder that has it")
	stock := flag.String("stock", "", "new bundle of the app for ZTE's side")
	version := flag.String("version", "", "version number (default: the next one)")
	identity := flag.String("identity", "", "list from identity.sh of what must never be shipped")
	flag.Parse()
	if err := pack(*app, *stock, *version, *identity); err != nil {
		fmt.Fprintln(os.Stderr, "pack:", err)
		os.Exit(1)
	}
}

func pack(app, stock, version, identity string) error {
	var p pins
	data, err := os.ReadFile("release.json")
	if err != nil {
		return err
	}
	if err := json.Unmarshal(data, &p); err != nil {
		return err
	}
	if app != "" {
		if p.App, err = takeApp(app); err != nil {
			return err
		}
	}
	if stock != "" {
		if p.StockApp, err = take(stock); err != nil {
			return err
		}
	}
	if version == "" {
		var a, b, c int
		if _, err := fmt.Sscanf(p.Version, "%d.%d.%d", &a, &b, &c); err != nil {
			return err
		}
		version = fmt.Sprintf("%d.%d.%d", a, b, c+1)
	}
	if !regexp.MustCompile(`^\d+\.\d+\.\d+$`).MatchString(version) {
		return fmt.Errorf("version %q is not like 1.2.3", version)
	}
	p.Version = version
	dist := filepath.Join("dist", version)
	if _, err := os.Stat(dist); err == nil {
		return fmt.Errorf("%s exists; a version is never built twice", dist)
	}

	private, err := readIdentity(identity)
	if err != nil {
		return err
	}
	fmt.Println("Checking the files")
	scripts, system, about, err := compose(p)
	if err != nil {
		return err
	}
	if err := checkIdentity(append(append([]file{}, scripts...), system...), private); err != nil {
		return err
	}
	fmt.Printf("  %d files; nothing of the %d private values, no private key and no password hash\n", len(system)+len(scripts), len(private))

	fmt.Println("Packing")
	const folder = "cmd/install/payload"
	if err := writeArchive(filepath.Join(folder, "scripts.tar.gz"), scripts); err != nil {
		return err
	}
	if err := writeArchive(filepath.Join(folder, "system.tar.gz"), system); err != nil {
		return err
	}
	if err := writeJSON(filepath.Join(folder, "release.json"), about); err != nil {
		return err
	}
	if err := os.MkdirAll(dist, 0o755); err != nil {
		return err
	}
	readme, err := os.ReadFile("OWNER-README.txt")
	if err != nil {
		return err
	}
	targets := []struct{ os, arch, label string }{
		{"windows", "amd64", "windows"},
		{"darwin", "arm64", "mac-apple-silicon"},
		{"darwin", "amd64", "mac-intel"},
		{"linux", "amd64", "linux-x86_64"},
		{"linux", "arm64", "linux-arm64"},
	}
	done := make(chan error)
	for _, t := range targets {
		go func() {
			err := build(dist, fmt.Sprintf("mc7510-installer-%s-%s", version, t.label), t.os, t.arch, readme)
			if err != nil {
				err = fmt.Errorf("%s: %w", t.label, err)
			}
			done <- err
		}()
	}
	for range targets {
		err = errors.Join(err, <-done)
	}
	if err != nil {
		return err
	}
	if err := writeSums(dist); err != nil {
		return err
	}
	if err := writeJSON("release.json", p); err != nil {
		return err
	}
	fmt.Printf("Installer %s is ready: %s, network owner %s, app for ZTE's side %s\n", version, about.App, about.Owner, about.StockApp)
	return nil
}

// build makes one system's installer and zips it with the owner's instructions.
func build(dist, name, system, arch string, readme []byte) error {
	program := "mc7510-installer"
	if system == "windows" {
		program += ".exe"
	}
	built := filepath.Join(dist, name+".tmp")
	cmd := exec.Command("go", "build", "-trimpath", "-buildvcs=false", "-ldflags=-s -w", "-o", built, "./cmd/install")
	cmd.Env = append(os.Environ(), "GOOS="+system, "GOARCH="+arch, "CGO_ENABLED=0")
	if out, err := cmd.CombinedOutput(); err != nil {
		return fmt.Errorf("%w\n%s", err, out)
	}
	if err := writeZip(filepath.Join(dist, name+".zip"), name, program, built, readme); err != nil {
		return err
	}
	fmt.Printf("  %s.zip\n", filepath.Join(dist, name))
	return os.Remove(built)
}

func writeJSON(name string, value any) error {
	data, err := json.MarshalIndent(value, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(name, append(data, '\n'), 0o644)
}

// readIdentity reads the private list: a kind and a value on each line.
func readIdentity(name string) ([]string, error) {
	data, err := os.ReadFile(name)
	if err != nil {
		return nil, fmt.Errorf("the list of private values is needed (make it with identity.sh): %w", err)
	}
	var values []string
	for line := range strings.Lines(string(data)) {
		fields := strings.Fields(line)
		// A run of one digit is a value the modem does not have.
		if len(fields) == 2 && len(fields[1]) >= 7 && strings.Trim(fields[1], fields[1][:1]+":") != "" {
			values = append(values, strings.ToLower(fields[1]))
		}
	}
	if len(values) < 5 {
		return nil, fmt.Errorf("%s has too few values to be a complete list", name)
	}
	return values, nil
}
