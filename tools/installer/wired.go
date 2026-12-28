package main

import (
	"bytes"
	_ "embed"
	"encoding/base64"
	"errors"
	"fmt"
	"net"
	"os"
	"strings"
	"time"

	"golang.org/x/crypto/ssh"
	"superconsole/installer/internal/owner"
)

//go:embed wired.sh
var wired string

func wireScript(mode, action, target string, files []file) string {
	var s strings.Builder
	fmt.Fprintf(&s, "set -eu\numask 077\nmode=%s\naction=%s\nexpected=%s\nproduct=%s\nverify_uploads() {\n:\n", mode, action, target, bootSHA)
	for _, f := range files {
		fmt.Fprintf(&s, "match %s %s\n", f.name, digest(f.data))
	}
	s.WriteString("}\n" + wired)
	return s.String()
}

func openWrtPin(out string) (ssh.PublicKey, error) {
	var pin ssh.PublicKey
	for _, line := range strings.Split(out, "\n") {
		if !strings.HasPrefix(line, "AKEY ") {
			continue
		}
		raw, err := base64.StdEncoding.DecodeString(strings.TrimPrefix(line, "AKEY "))
		if err != nil || pin != nil {
			return nil, errors.New("invalid A host key record")
		}
		pin, err = ssh.ParsePublicKey(raw)
		if err != nil || pin.Type() != ssh.KeyAlgoED25519 {
			return nil, errors.New("invalid A host key")
		}
	}
	if pin == nil {
		return nil, errors.New("missing SSH identity for A")
	}
	return pin, nil
}

func wiredIdentity(in *input, path string) (ssh.Signer, error) {
	if path == "" {
		return nil, errors.New("specify the owner's Ed25519 SSH key with --key for reconnection to A")
	}
	raw, e := os.ReadFile(path)
	if e != nil {
		return nil, e
	}
	k, e := ssh.ParsePrivateKey(raw)
	var locked *ssh.PassphraseMissingError
	if errors.As(e, &locked) {
		secret, err := in.secret("Unlock SSH key for first boot: ")
		if err != nil {
			return nil, err
		}
		k, e = ssh.ParsePrivateKeyWithPassphrase(raw, []byte(secret))
	}
	if e != nil {
		return nil, e
	}
	if k.PublicKey().Type() != ssh.KeyAlgoED25519 {
		return nil, errors.New("A requires an Ed25519 owner key")
	}
	return k, nil
}

func runWired(run runFunc, in *input, opt options, boot file) error {
	if opt.directory != "" {
		return errors.New("A-only installation uses the E5 factory filesystem. Omit --runtime-dir")
	}
	if digest(radioHelper) != helperDigest {
		return errors.New("damaged radio helper")
	}
	if opt.mode == "finish" {
		return finishE5(run, opt.check)
	}
	if opt.mode != "install" && opt.mode != "switch" {
		return errors.New("unknown A-only operation")
	}
	out, e := run("sh -s", strings.NewReader(wireScript(opt.mode, "check", "", nil)))
	if e != nil {
		return e
	}
	if out != "READY b" && !(opt.mode == "switch" && out == "READY a") {
		return errors.New("unexpected E5 state. Start on stock B")
	}
	target := "a"
	if out == "READY a" {
		target = "b"
	}
	install := opt.mode == "install"
	var files []file
	var signer ssh.Signer

	if install {
		signer, e = wiredIdentity(in, opt.key)
		if e != nil {
			return e
		}
		if net.ParseIP(opt.ahost) == nil {
			return errors.New("invalid OpenWrt address")
		}
		if _, _, e = owner.Assemble(run, "wired", "", true); e != nil {
			return e
		}
		fmt.Println("Stock B confirmed. All 352 initial files matched.")
		fmt.Println("The two radio programs will be checked on A against the inactive factory image after reboot.")
		fmt.Println("Installation would erase A and install OpenWrt. Stock B and its SSH access are preserved.")
	} else {
		fmt.Println("Switch to", target, "without installing software.")
	}
	if opt.check {
		fmt.Println("Read-only preflight finished.")
		return nil
	}
	word := strings.ToUpper(opt.mode)
	answer, e := in.line("Keep Ethernet and power connected. Type " + word + " to proceed and reboot: ")
	if e != nil || answer != word {
		return errors.New("cancelled before any changes")
	}
	dir := ""
	if install {
		pw, err := in.secret("New OpenWrt root password (12–128 bytes): ")
		if err != nil {
			return err
		}
		repeat, err := in.secret("Repeat password: ")
		if err != nil || pw != repeat {
			return errors.New("passwords did not match")
		}
		settingsFile, err := settings(pw)
		if err != nil {
			return err
		}
		image, _, err := owner.Assemble(run, "wired", "", false)
		if err != nil {
			return err
		}
		fmt.Println("Verified initial image. Preparing temporary RAM staging on B.")
		files = []file{boot, {"rootfs_a.ubi", image}, {"settings.tgz", settingsFile}, {"owner.pub", ssh.MarshalAuthorizedKey(signer.PublicKey())}}
		dir, e = run("umask 077; mktemp -d /tmp/e5-install.XXXXXX", nil)
		if e != nil {
			return e
		}
		if !folder.MatchString(dir) {
			return errors.New("invalid RAM staging folder")
		}
		defer func() {
			// Never recurse into a possible mount point on an interrupted transaction.
			run("cd "+dir+" && rm -f boot_a.img rootfs_a.ubi settings.tgz owner.pub sysupgrade.tgz config/etc/shadow config/etc/config/boot_success config/etc/dropbear/dropbear_ed25519_host_key config/etc/dropbear/authorized_keys; rmdir config/etc/config config/etc/dropbear config/etc config "+dir+" 2>/dev/null || :", nil)
		}()
		for _, f := range files {
			if _, err = run("cd "+dir+" && umask 077 && cat > "+f.name, bytes.NewReader(f.data)); err != nil {
				return err
			}
		}
	}
	cmd := "sh -s"
	if dir != "" {
		cmd = "cd " + dir + " && sh -s"
	}
	fmt.Println("Checking uploads and boot records before applying the change. Keep power connected.")
	out, e = run(cmd, strings.NewReader(wireScript(opt.mode, "apply", target, files)))
	var pin ssh.PublicKey
	if install {
		var pinErr error
		pin, pinErr = openWrtPin(out)
		if pinErr == nil {
			fmt.Println("OpenWrt A SSH fingerprint", ssh.FingerprintSHA256(pin))
		}
		if e == nil && pinErr != nil {
			return pinErr
		}
	}
	if e != nil {
		return fmt.Errorf("E5 did not confirm completion. Check the selected slot before rebooting: %w", e)
	}
	if !strings.HasSuffix("\n"+out, "\nSELECTED "+target) {
		return errors.New("slot selection unconfirmed. Do not reboot")
	}
	fmt.Println("Verified selector for slot", target)
	out, e = run("sh -s", strings.NewReader(wireScript(opt.mode, "restart", target, nil)))
	if out != "RESTART" {
		return fmt.Errorf("restart unconfirmed (%v). Check slot state", e)
	}
	if !install {
		fmt.Println("Restart requested.")
		return nil
	}
	fmt.Println("Waiting for pinned OpenWrt SSH at", opt.ahost)
	client, e := connectPinned(net.JoinHostPort(opt.ahost, "22"), signer, pin, time.Now().Add(6*time.Minute))
	if e != nil {
		return fmt.Errorf("A reconnection failed. Use --finish-e5 with the printed A fingerprint: %w", e)
	}
	defer client.Close()
	return finishE5(remote(client), false)
}

//go:embed radio-helper.bin
var radioHelper []byte

//go:embed factory.sh
var factoryScript string

//go:embed finish.sh
var finishScript string

func finishE5(run runFunc, check bool) error {
	scriptFor := func(action string) string {
		var s strings.Builder
		fmt.Fprintf(&s, "set -eu\numask 077\nmode=status\naction=%s\nproduct=%s\natcid=%s\nril=%s\n", action, bootSHA, atcidDigest, rilDigest)
		s.WriteString("verify_uploads(){ match atcid \"$atcid\"; match ql_ril_service \"$ril\"; }\n")
		return s.String() + finishScript
	}
	out, e := run("sh -s", strings.NewReader(scriptFor("check")))
	if e != nil {
		return e
	}
	if out != "A VERIFIED" {
		return errors.New("unverified first boot")
	}
	fmt.Println("OpenWrt A acknowledged. Verified the initial filesystem and four boot records.")
	dir, e := run("umask 077; mktemp -d /tmp/e5-install.XXXXXX", nil)
	if e != nil {
		return e
	}
	if !folder.MatchString(dir) {
		return errors.New("invalid A staging directory")
	}
	defer func() { run("cd "+dir+" && rm -f atcid ql_ril_service radio-helper && rmdir "+dir, nil) }()
	if digest(radioHelper) != helperDigest {
		return errors.New("invalid E5 local helper")
	}
	if _, e = run("cd "+dir+" && umask 077 && cat > radio-helper", bytes.NewReader(radioHelper)); e != nil {
		return e
	}
	action := "prepare"
	if check {
		action = "check"
	}
	script := fmt.Sprintf("set -eu\numask 077\nmode=status\naction=%s\nproduct=%s\nhelper=%s\n", action, bootSHA, helperDigest) + factoryScript
	out, e = run("cd "+dir+" && sh -s", strings.NewReader(script))
	if e != nil {
		return fmt.Errorf("B factory verification failed. A remains available on Ethernet: %w", e)
	}
	if out != "FACTORY PAIR VERIFIED" {
		return fmt.Errorf("incomplete B verification: %s", out)
	}
	fmt.Println("Verified both programs and their OpenWrt outputs on the E5. Stock B detached.")
	if check {
		return nil
	}
	out, e = run("cd "+dir+" && sh -s", strings.NewReader(scriptFor("finish")))
	if e != nil {
		return e
	}
	if out != "RADIO PROVISIONED" {
		return errors.New("radio provisioning unconfirmed")
	}
	fmt.Println("Verified the radio pair on A. Waiting for the radio supervisor.")
	out, e = run("sh -s", strings.NewReader(`set -eu
i=0
while [ "$i" -lt 60 ]; do
 if [ -e /tmp/e5-radio/ready ] && pidof atcid >/dev/null && pidof ql_ril_service >/dev/null; then
  echo READY
  exit 0
 fi
 sleep 3
 i=$((i+1))
done
exit 1
`))
	if e != nil || out != "READY" {
		return fmt.Errorf("radio readiness unconfirmed. Wired management remains on A (%v)", e)
	}
	fmt.Println("A radio services ready. Verify cellular registration and traffic separately. B remains stock.")
	return nil
}
