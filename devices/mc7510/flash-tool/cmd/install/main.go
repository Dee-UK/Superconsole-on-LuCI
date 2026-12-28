// Command install puts OpenWrt with SuperConsole into the unused slot of a rooted ZTE MC7510 over
// SSH, and the SuperConsole app beside ZTE's own firmware in the slot that is running.
package main

import (
	"bytes"
	"crypto/tls"
	"embed"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"net/http"
	"os"
	"runtime"
	"strings"
	"time"

	"superconsole/mc7510-flash/internal/crypt"
	"superconsole/mc7510-flash/internal/modem"
)

// Filled by cmd/pack; without a payload the program only says so.
//
//go:embed payload
var payload embed.FS

type release struct {
	Version  string `json:"version"`
	App      string `json:"app"`
	Owner    string `json:"owner"`
	StockApp string `json:"stock_app"`
	// Room needed in the modem's memory for the files and the image built there.
	SpaceKB int `json:"space_kb"`
}

func main() {
	target := &modem.Target{}
	flag.StringVar(&target.Host, "host", "", "the modem's address")
	flag.StringVar(&target.Port, "port", "22", "SSH port")
	flag.StringVar(&target.User, "user", "root", "SSH user")
	flag.StringVar(&target.KeyFile, "key", "", "SSH private key file (otherwise your usual keys, then a password)")
	check := flag.Bool("check", false, "only check the modem; change nothing")
	version := flag.Bool("version", false, "print the version")
	flag.Parse()

	r := release{}
	data, err := payload.ReadFile("payload/release.json")
	if err == nil {
		err = json.Unmarshal(data, &r)
	}
	if err != nil {
		fmt.Println("This program was built without its release files. Build it with pack.sh.")
		os.Exit(1)
	}
	if *version {
		fmt.Printf("%s (OpenWrt app %s, network owner %s, app for ZTE's side %s)\n", r.Version, r.App, r.Owner, r.StockApp)
		return
	}
	in := newInput()
	err = install(target, r, in, *check)
	if err != nil {
		fmt.Printf("\nStopped: %s\n", err)
	}
	// Started by a double click, the window would close before anyone could read it.
	if runtime.GOOS == "windows" && flag.NFlag() == 0 {
		in.line("\nPress Enter to close. ")
	}
	if err != nil {
		os.Exit(1)
	}
}

func say(format string, args ...any) { fmt.Printf(format+"\n", args...) }

func install(target *modem.Target, r release, in *input, checkOnly bool) error {
	say("SuperConsole installer for the ZTE MC7510, version %s\n", r.Version)
	var err error
	if target.Host == "" {
		if target.Host, err = in.line("The modem's address: "); err != nil {
			return err
		}
	}
	target.Password = func() (string, error) {
		return in.secret(fmt.Sprintf("SSH password for %s on the modem: ", target.User))
	}
	target.Passphrase = func(file string) (string, error) { return in.secret("Passphrase for " + file + ": ") }
	m, err := target.Connect()
	if err != nil {
		return fmt.Errorf("could not sign in to the modem over SSH: %w", err)
	}
	defer m.Close()
	say("Connected. The modem's SSH key is %s", target.Fingerprint())

	defer m.Remove()
	if err := send(m, "scripts.tar.gz", false); err != nil {
		return err
	}
	progress := func(text string) { say("  %s", text) }
	facts, err := m.Step("facts", "", progress)
	if err != nil {
		return err
	}
	problems, warnings := modem.Assess(facts, r.SpaceKB, time.Now())
	if len(problems) > 0 {
		say("\nThis modem cannot be installed as it is. Nothing was changed.")
		for _, p := range problems {
			say("  - %s", p)
		}
		return errors.New("the modem did not pass the checks")
	}
	live := strings.ToUpper(facts["slot"])
	other := map[string]string{"A": "B", "B": "A"}[live]
	say(`
  Firmware      %s
  Slot %s        ZTE's firmware, running now. It stays, and gets the SuperConsole app.
  Slot %s        Not in use. It will be overwritten with OpenWrt and SuperConsole.
  Settings      %s`, facts["firmware"], live, other, map[string]string{
		"none": "None from an earlier SuperConsole. OpenWrt starts with this modem's own network settings.",
		"kept": "SuperConsole was installed before. Its settings are kept.",
	}[facts["settings"]])
	for _, w := range warnings {
		say("\nWarning: %s", w)
	}
	if checkOnly {
		say("\nThe modem passed the checks. Nothing was changed.")
		return nil
	}
	say("\nThe modem restarts at the end, so the connection drops for several minutes. Keep the power on.")
	word := "INSTALL"
	if len(warnings) > 0 {
		word = "INSTALL ANYWAY"
	}
	if answer, err := in.line(fmt.Sprintf("To overwrite slot %s, type %s: ", other, word)); err != nil || !strings.EqualFold(answer, word) {
		return errors.New("not confirmed. Nothing was changed")
	}
	stockHash, openwrtHash, err := choosePassword(in, facts["settings"] == "kept" && facts["stocklogin"] == "yes")
	if err != nil {
		return err
	}

	say("\n1. Sending the files")
	if err := send(m, "system.tar.gz", true); err != nil {
		return err
	}
	if _, err := m.Step("unpacked", "", progress); err != nil {
		return err
	}
	for i, step := range []struct{ title, name, input string }{
		{"Building OpenWrt from this modem's own system", "build", ""},
		{"Installing the SuperConsole app on ZTE's side", "stock", stockHash},
		{"Writing slot " + other, "write", ""},
		{"Preparing OpenWrt's settings", "state", openwrtHash},
		{"Choosing slot " + other + " for the next start", "arm", ""},
	} {
		say("%d. %s", i+2, step.title)
		if _, err := m.Step(step.name, step.input, progress); err != nil {
			return fmt.Errorf("%w. ZTE's firmware in slot %s still starts as before", err, live)
		}
	}
	say("7. Restarting the modem")
	if _, err := m.Step("restart", "", progress); err != nil {
		return fmt.Errorf("the modem did not restart: %w. Restart it yourself to start OpenWrt", err)
	}
	m.Close()
	return await(target, facts, other)
}

// choosePassword returns the hashes for ZTE's side and OpenWrt's side, or "-" for each to keep
// the current password. The password itself never leaves this computer.
func choosePassword(in *input, keep bool) (stock, openwrt string, err error) {
	say("\nChoose the SuperConsole password. You sign in as \"superconsole\" with it, in OpenWrt and in ZTE's")
	say("firmware. Use at least 12 characters.")
	prompt := "New password: "
	if keep {
		prompt = "New password (press Enter to keep the current one): "
	}
	for range 5 {
		first, err := in.secret(prompt)
		if err != nil {
			return "", "", err
		}
		if first == "" && keep {
			return "-", "-", nil
		}
		if problem := weak(first); problem != "" {
			say("%s", problem)
			continue
		}
		second, err := in.secret("The same password again: ")
		if err != nil {
			return "", "", err
		}
		if first != second {
			say("The two did not match.")
			continue
		}
		return crypt.MD5(first, crypt.Salt(8)), crypt.SHA512(first, crypt.Salt(16), 50000), nil
	}
	return "", "", errors.New("no password was chosen. Nothing was changed")
}

func weak(password string) string {
	if len([]rune(password)) < 12 {
		return "That is shorter than 12 characters."
	}
	if len(password) > 128 {
		return "That is too long."
	}
	if strings.ContainsFunc(password, func(r rune) bool { return r < ' ' || r == 0x7f }) {
		return "That contains a character that cannot be typed on a sign-in page."
	}
	if strings.Trim(password, password[:1]) == "" {
		return "That is one character repeated."
	}
	return ""
}

func send(m *modem.Modem, name string, show bool) error {
	data, err := payload.ReadFile("payload/" + name)
	if err != nil {
		return err
	}
	reader := io.Reader(bytes.NewReader(data))
	if show {
		reader = &meter{reader: reader, total: len(data)}
	}
	if err := m.Send(reader); err != nil {
		return fmt.Errorf("sending the files failed: %w", err)
	}
	return nil
}

// meter reports each tenth of a transfer.
type meter struct {
	reader      io.Reader
	done, total int
	shown       int
}

func (p *meter) Read(b []byte) (int, error) {
	n, err := p.reader.Read(b)
	p.done += n
	if tenth := p.done * 10 / p.total; tenth > p.shown {
		p.shown = tenth
		say("  %d%% of %d MB", tenth*10, p.total>>20)
	}
	return n, err
}

// The modem returns to ZTE's firmware by itself if OpenWrt is not ready within five minutes.
const patience = 12 * time.Minute

func await(target *modem.Target, before map[string]string, slot string) error {
	say("  OpenWrt's first start takes two to five minutes")
	seen := 0
	for start := time.Now(); time.Since(start) < patience; time.Sleep(retry) {
		m, err := target.Connect()
		if err != nil {
			// SSH belongs to whatever rooted this modem and may not start in the new slot.
			if seen++; !openWrtAnswers(target.Host) {
				seen = 0
			}
			if time.Duration(seen)*retry >= time.Minute {
				finished(slot, target.Host)
				say("\nSSH did not come back, so this comes from OpenWrt's web page alone.")
				return nil
			}
			continue
		}
		seen = 0
		done, err := outcome(m, before, slot)
		m.Close()
		if done {
			return err
		}
	}
	return fmt.Errorf("the modem did not answer at %s after the restart. If its address changed, open the new one in a browser", target.Host)
}

var retry = 10 * time.Second

// outcome reports whether the restart has finished, and how.
func outcome(m *modem.Modem, before map[string]string, slot string) (bool, error) {
	defer m.Remove()
	if err := send(m, "scripts.tar.gz", false); err != nil {
		return false, nil
	}
	now, err := m.Step("outcome", "", func(string) {})
	if err != nil || now["boot"] == before["boot"] {
		return false, nil
	}
	if now["system"] == "openwrt" && strings.EqualFold(now["slot"], slot) {
		if now["accepted"] != "yes" {
			return false, nil
		}
		finished(slot, now["lan"])
		return true, nil
	}
	say("\nWhat OpenWrt recorded:")
	m.Step("log", "", func(text string) { say("  %s", text) })
	return true, fmt.Errorf("OpenWrt did not start properly, so the modem went back to ZTE's firmware in slot %s", strings.ToUpper(now["slot"]))
}

// openWrtAnswers looks for a page file that ZTE's web server refuses to serve. The certificate
// is the modem's own and brand new, so there is nothing to check it against.
func openWrtAnswers(host string) bool {
	client := http.Client{Timeout: 5 * time.Second, Transport: &http.Transport{TLSClientConfig: &tls.Config{InsecureSkipVerify: true}}}
	defer client.CloseIdleConnections()
	answer, err := client.Head("https://" + host + "/luci-static/resources/cbi.js")
	if err != nil {
		return false
	}
	answer.Body.Close()
	return answer.StatusCode == http.StatusOK
}

func finished(slot, address string) {
	say(`
Finished. OpenWrt runs from slot %s and starts from now on.

  OpenWrt              https://%s/
  From ZTE's firmware  https://%s:8443/
  Sign in as           superconsole, with the password you chose

Your browser warns about the certificate the first time, because the modem made it itself.
To change between OpenWrt and ZTE's firmware, use the Reboot page in either one.`, slot, address, address)
}
