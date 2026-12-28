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

var receipt = regexp.MustCompile(`^(READY|SELECTED) ([ab]) ([0-9a-f]{64})$`)
var folder = regexp.MustCompile(`^/tmp/y5-install\.[A-Za-z0-9]+$`)

func runScript(run runFunc, command, script, want string) (string, string, error) {
	out, err := run(command, strings.NewReader(script))
	lines := strings.Split(out, "\n")
	for _, s := range lines[:len(lines)-1] {
		fmt.Println(s)
	}
	if err != nil {
		return "", "", err
	}
	fields := receipt.FindStringSubmatch(lines[len(lines)-1])
	if fields == nil || fields[1] != want {
		return "", "", errors.New("missing or invalid router response, check boot state before restarting")
	}
	return fields[2], fields[3], nil
}

func install(run runFunc, in *input, mode string, check bool, image []byte) error {
	base := fmt.Sprintf("set -eu\numask 077\nmode=%s\now_boot=%s\now_rom=%s\now_size=%d\napp_manifest=%s\n", mode, bootSHA, romSHA, romSize, filesSHA)
	script := slots + "\n" + modem
	active, state, err := runScript(run, "sh -s", base+"action=check\n"+script, "READY")
	if err != nil {
		return err
	}
	other := map[string]string{"a": "b", "b": "a"}[active]
	fmt.Printf("Y5-210MU checks passed. Slot %s is running. Slot %s is dormant.\n", active, other)
	confirm := "INSTALL"
	if mode == "switch" {
		confirm = "SWITCH"
		fmt.Printf("Select confirmed slot %s and reboot. Both installations will be kept.\n", other)
	} else {
		fmt.Printf("Keep stock in %s and add SuperConsole. ERASE boot and root including all settings in %s.\n", active, other)
		fmt.Println("The new system is unsigned development firmware. Recovery may require USB.")
	}
	if check {
		fmt.Println("Read-only check finished. Nothing installed.")
		return nil
	}
	s, e := in.line("Use wired Ethernet and stable power. Type " + confirm + " to proceed and reboot: ")
	if e != nil || s != confirm {
		return errors.New("cancelled before making changes")
	}
	var packed []byte
	var rootHash string
	if mode == "install" {
		pass, e := in.secret("New OpenWrt root password (12–128 bytes): ")
		if e != nil {
			return e
		}
		repeat, e := in.secret("Repeat password: ")
		if e != nil || pass != repeat {
			return errors.New("passwords did not match")
		}
		packed, rootHash, e = personalise(image, pass)
		if e != nil {
			return e
		}
	}
	dir, err := run("umask 077; mktemp -d /tmp/y5-install.XXXXXX", nil)
	if err != nil {
		return err
	}
	if !folder.MatchString(dir) {
		return errors.New("invalid staging directory")
	}
	clean := func() { run("rm -rf "+dir, nil) }
	cleaned := false
	defer func() {
		if !cleaned {
			clean()
		}
	}()
	params := fmt.Sprintf("action=apply\nexpected_slot=%s\nexpected_state=%s\n", active, state)
	if mode == "install" {
		for _, item := range []struct {
			name string
			data []byte
		}{{"app.ipk", app}, {"capability", capability}, {"boot.gz", boot}, {"root.gz", packed}} {
			fmt.Println("Sending", item.name)
			if _, err := run("umask 077; cat > "+dir+"/"+item.name, bytes.NewReader(item.data)); err != nil {
				return err
			}
		}
		params += fmt.Sprintf("app_hash=%s\ncap_hash=%s\nboot_gz=%s\nroot_gz=%s\now_root=%s\n", stockSHA, digest(capability), digest(boot), digest(packed), rootHash)
	}
	fmt.Println("Rechecking the router and applying the confirmed changes. Keep power connected.")
	selected, after, err := runScript(run, "cd "+dir+" && sh -s", base+params+script, "SELECTED")
	if err != nil {
		return fmt.Errorf("did not verify completion. Do not reboot until the slot state is checked. %w", err)
	}
	if selected != other || after == state {
		return errors.New("unexpected boot selection, do not reboot")
	}
	clean()
	cleaned = true
	fmt.Printf("Slot %s selected and verified. Requesting restart.\n", selected)
	out, err := run("test \"$(sha256sum /dev/mmcblk0p1 | cut -d' ' -f1)\" = "+after+" && sync && echo RESTART && reboot", nil)
	if out != "RESTART" {
		return fmt.Errorf("restart not confirmed. Check the router before retrying (%v)", err)
	}
	if err != nil {
		fmt.Println("SSH closed during the restart request. Check the router before taking any further action.")
	}
	fmt.Println("Allow five minutes. Renew DHCP. OpenWrt uses https://192.168.1.1/ and user root. Stock keeps its original address.")
	fmt.Println("Restart requested. Boot success has not yet been checked. Use --status after reconnecting.")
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
	flag.Parse()
	fmt.Println("SuperConsole for GreenPacket Y5-210MU", version, "— private engineering test")
	err := func() error {
		if flag.NArg() != 0 {
			return errors.New("unexpected arguments, see --help")
		}
		image, err := checkedRoot()
		if err != nil {
			return err
		}
		if *verify {
			fmt.Println("Verified stock IPK, boot image, root and overlay template.")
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
		run := remote(client)
		if *status {
			out, e := run("sh -s", strings.NewReader("set -eu\n"+slots+`
identify
record "$misc"
echo "Running slot $active on $(uname -r)"
case "$own" in ????0100) echo 'Slot marked successful' ;; *) echo 'Slot not confirmed' ;; esac
if [ -x /usr/libexec/y5-install/start ]; then
    if [ "$(cat /var/run/y5-confirmed 2>/dev/null)" = "$active" ]; then echo 'This boot passed the OpenWrt health check'
    else echo 'This boot has not passed the OpenWrt health check'; exit 1; fi
fi
`))
			fmt.Println(out)
			return e
		}
		mode := "install"
		if *change {
			mode = "switch"
		}
		return install(run, in, mode, *check, image)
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
