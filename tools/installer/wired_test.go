package main

import (
	"bytes"
	"crypto/ed25519"
	"crypto/rand"
	"encoding/base64"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"

	"golang.org/x/crypto/ssh"
	"superconsole/installer/internal/owner"
)

func TestWiredPin(t *testing.T) {
	pub, _, _ := ed25519.GenerateKey(rand.Reader)
	key, _ := ssh.NewPublicKey(pub)
	record := "AKEY " + base64.StdEncoding.EncodeToString(key.Marshal())
	pin, e := openWrtPin("before\n" + record + "\nSELECTED a")
	if e != nil || !bytes.Equal(pin.Marshal(), key.Marshal()) {
		t.Fatal(e)
	}
	for _, bad := range []string{"", "AKEY fake", record + "\n" + record} {
		if _, e := openWrtPin(bad); e == nil {
			t.Fatal("invalid key accepted")
		}
	}
}
func TestWiredIsolation(t *testing.T) {
	for _, banned := range []string{"opkg install", "sh install.sh", "stock_a", "mtd42 -", "rootfs_b.ubi", "/etc/init.d/memohi restart", "mount -o bind", "22222"} {
		if strings.Contains(wired, banned) {
			t.Fatal(banned)
		}
	}
	for _, s := range []string{wired, finishScript, factoryScript} {
		c := exec.Command("sh", "-n")
		c.Stdin = strings.NewReader(s)
		if out, e := c.CombinedOutput(); e != nil {
			t.Fatal(string(out), e)
		}
	}
	for _, model := range []string{"Y5-210MU", "ER701", "MC7510"} {
		if _, e := identify(func(string, io.Reader) (string, error) { return model, nil }, options{mode: "install", keepB: true}); e == nil {
			t.Fatal("accepted", model)
		}
	}
}
func TestWiredImage(t *testing.T) {
	d := os.Getenv("SC_TEST_INPUTS")
	if d == "" {
		t.Skip("private fixtures not present")
	}
	run := func(string, io.Reader) (string, error) { t.Fatal("unexpected SSH"); return "", nil }
	img, app, e := owner.Assemble(run, "wired", filepath.Join(d, "wired"), false)
	if e != nil || len(img) == 0 || app != nil {
		t.Fatal("wired image", e)
	}
	if fixture := os.Getenv("SC_WIRED_SIM"); fixture != "" {
		f, e := payload()
		if e != nil {
			t.Fatal(e)
		}
		b, e := settings("temporary fixture passphrase")
		if e != nil {
			t.Fatal(e)
		}
		pub, _, _ := ed25519.GenerateKey(rand.Reader)
		key, _ := ssh.NewPublicKey(pub)
		files := []file{f[0], {"rootfs_a.ubi", img}, {"settings.tgz", b}, {"owner.pub", ssh.MarshalAuthorizedKey(key)}}
		for _, n := range files {
			if e := os.WriteFile(filepath.Join(fixture, n.name), n.data, 0600); e != nil {
				t.Fatal(e)
			}
		}
		for _, a := range []string{"check", "apply", "restart"} {
			if e := os.WriteFile(filepath.Join(fixture, "wired-"+a), []byte(wireScript("install", a, "a", files)), 0600); e != nil {
				t.Fatal(e)
			}
		}
	}
}

func TestFinishAfterBoot(t *testing.T) {
	for _, test := range []string{"check", "wrongroot", "complete", "interrupted", "factory-refused", "unexpected-result"} {
		var commands []string
		mock := func(cmd string, r io.Reader) (string, error) {
			commands = append(commands, cmd)
			if r == nil {
				if strings.Contains(cmd, "mktemp") {
					return "/tmp/e5-install.test", nil
				}
				return "", nil
			}
			data, e := io.ReadAll(r)
			if e != nil {
				t.Fatal(e)
			}
			if strings.Contains(cmd, "cat > ") {
				name := strings.Split(cmd, "cat > ")[1]
				if name != "radio-helper" || !bytes.Equal(radioHelper, data) || digest(data) != helperDigest {
					t.Fatal("wrong program", name)
				}
				if test == "interrupted" {
					return "", io.ErrUnexpectedEOF
				}
				return "", nil
			}
			if strings.HasSuffix(string(data), factoryScript) {
				action := "prepare"
				if test == "check" {
					action = "check"
				}
				if !strings.Contains(string(data), "\naction="+action+"\n") {
					t.Fatal(test, "wrong factory action")
				}
				if test == "factory-refused" {
					return "", io.ErrUnexpectedEOF
				}
				if test == "unexpected-result" {
					return "PARTIAL", nil
				}
				return "FACTORY PAIR VERIFIED", nil
			}
			if strings.Contains(string(data), "action=check") {
				if test == "wrongroot" {
					return "", io.ErrUnexpectedEOF
				}
				return "A VERIFIED", nil
			}
			if strings.Contains(string(data), "action=finish") {
				if fixture := os.Getenv("SC_WIRED_SIM"); fixture != "" {
					if e := os.WriteFile(filepath.Join(fixture, "finish"), data, 0600); e != nil {
						t.Fatal(e)
					}

				}
				return "RADIO PROVISIONED", nil
			}
			return "READY", nil
		}
		e := finishE5(mock, test == "check")
		if (test == "check" || test == "complete") != (e == nil) {
			t.Fatal(test, e)
		}
		counts := map[string]int{"check": 5, "wrongroot": 1, "complete": 7, "interrupted": 4, "factory-refused": 5, "unexpected-result": 5}
		if len(commands) != counts[test] || (test != "wrongroot" && !strings.Contains(commands[len(commands)-1], "rmdir")) {
			t.Fatal(test, commands)
		}
	}
}
