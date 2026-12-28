package main

import (
	"bytes"
	"errors"
	"flag"
	"fmt"
	"os"
	"regexp"
	"strings"
	"time"
)

var folder = regexp.MustCompile("^/tmp/e5-install[.][A-Za-z0-9]+$")

func script(mode, action string, files []file) string {
	var s strings.Builder
	fmt.Fprintf(&s, "set -eu\numask 077\nmode=%s\naction=%s\nproduct=%s\nmanifest=%s\n", mode, action, bootSHA, filesSHA)
	s.WriteString("verify_uploads() {\n: \n")
	for _, f := range files {
		fmt.Fprintf(&s, "match %s %s\n", f.name, digest(f.data))
	}
	s.WriteString("}\n")
	s.WriteString(stockA + "\n" + modem)
	return s.String()
}
func transaction(run runFunc, in *input, mode string, check bool, files []file) error {
	out, err := run("sh -s", strings.NewReader(script(mode, "check", nil)))
	fmt.Println(out)
	if err != nil {
		return err
	}
	if mode == "status" || mode == "app" {
		return nil
	}
	if out != "READY b" && out != "READY a" {
		return errors.New("unrecognised boot state")
	}
	target := "a"
	if out == "READY a" {
		target = "b"
	}
	if mode == "install" {
		if target != "a" {
			return errors.New("only A can receive this E5 build")
		}
		fmt.Println("Keep stock B, add the legacy radio app and restart button. ERASE all boot, firmware and settings in A. USB recovery may be needed.")
	} else {
		fmt.Println("Switch to slot", target, "without installing firmware.")
	}
	if check {
		fmt.Println("Read-only check finished.")
		return nil
	}
	word := strings.ToUpper(mode)
	answer, err := in.line("Use wired Ethernet and stable power. Type " + word + " to proceed and reboot: ")
	if err != nil || answer != word {
		return errors.New("cancelled before making changes")
	}
	dir := ""
	if mode == "install" {
		pass, e := in.secret("New OpenWrt root password (12–128 bytes): ")
		if e != nil {
			return e
		}
		repeat, e := in.secret("Repeat password: ")
		if e != nil || pass != repeat {
			return errors.New("passwords did not match")
		}
		config, e := settings(pass)
		if e != nil {
			return e
		}
		files = append(files, file{"sysupgrade.tgz", config})
		dir, e = run("umask 077; mktemp -d /tmp/e5-install.XXXXXX", nil)
		if e != nil {
			return e
		}
		if !folder.MatchString(dir) {
			return errors.New("unexpected staging path")
		}
		defer func() {
			// Never recurse into a mount if a UBIFS unmount failed.
			cmd := "cd " + dir + " && rm -f approved.sha256 lan"
			for _, f := range files {
				cmd += " " + f.name
			}
			run(cmd+"; rmdir "+dir+" 2>/dev/null || :", nil)
		}()
		for _, f := range files {
			fmt.Println("Sending", f.name)
			if _, e := run("umask 077; cat > "+dir+"/"+f.name, bytes.NewReader(f.data)); e != nil {
				return e
			}
		}
	} else {
		files = nil
	}
	cmd := "sh -s"
	if dir != "" {
		cmd = "cd " + dir + " && " + cmd
	}
	fmt.Println("Rechecking the E5. Keep power connected.")
	out, err = run(cmd, strings.NewReader("expected="+target+"\n"+script(mode, "apply", files)))
	fmt.Println(out)
	if err != nil || !strings.HasSuffix("\n"+out, "\nSELECTED "+target) {
		return fmt.Errorf("completion could not be verified (%v). Do not reboot or retry until the slots have been checked", err)
	}
	out, err = run("sh -s", strings.NewReader("expected="+target+"\n"+script(mode, "restart", nil)))
	if out != "RESTART" {
		return fmt.Errorf("restart not confirmed (%v). Check slot state before retrying", err)
	}
	fmt.Println("Restart requested. Allow five minutes and renew DHCP. OpenWrt defaults to https://192.168.1.1/ and stock retains its existing address. Reconnect with --status to check the boot.")
	return nil
}
func main() {
	in := newInput()
	host := flag.String("host", "", "router address")
	port := flag.String("port", "22", "SSH port")
	user := flag.String("user", "root", "SSH account with UID 0")
	key := flag.String("key", "", "private SSH key file")
	fp := flag.String("fingerprint", "", "known SHA256:… SSH host fingerprint")
	check := flag.Bool("check", false, "check compatibility without making changes")
	change := flag.Bool("switch", false, "switch between two confirmed installations and reboot")
	status := flag.Bool("status", false, "show the running slot and its confirmation state, read only")
	verify := flag.Bool("verify", false, "check the embedded files offline and exit")
	access := flag.Bool("stock-app", false, "open stock SuperConsole over a temporary SSH tunnel")
	bhost := flag.String("stock-b-host", "", "stock B address after restart (defaults to --host)")
	flag.Parse()
	fmt.Println("SuperConsole for E5-250MA", version, "— private engineering test")
	err := func() error {
		if flag.NArg() != 0 {
			return errors.New("unexpected arguments, see --help")
		}
		if (*status && (*change || *access)) || (*access && *change) {
			return errors.New("select a single action")
		}
		files, err := payload()
		if err != nil {
			return err
		}
		if *verify {
			fmt.Println("Verified E5 stock IPK, return control, signed boot image and UBI payload.")
			return nil
		}
		if *host == "" {
			*host, err = in.line("Router address: ")
			if err != nil || *host == "" {
				return errors.New("address required")
			}
		}
		client, err := signIn(in, *host, *port, *user, *key, *fp)
		if err != nil {
			return err
		}
		defer client.Close()
		go func() {
			for {
				time.Sleep(20 * time.Second)
				if _, _, e := client.SendRequest("keepalive@openssh.com", true, nil); e != nil {
					return
				}
			}
		}()
		mode := "install"
		switch {
		case *change:
			mode = "switch"
		case *status:
			mode = "status"
		case *access:
			mode = "app"
		}
		if *bhost == "" {
			*bhost = *host
		}
		return runE5(client, in, mode, *check, files, *bhost)
	}()
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
	}
	if in.terminal && len(os.Args) == 1 {
		in.line("Press Enter to close.")
	}
	if err != nil {
		os.Exit(1)
	}
}
