package main

import (
	"archive/tar"
	"bufio"
	"bytes"
	"compress/gzip"
	"crypto/ed25519"
	"crypto/rand"
	"encoding/base64"
	"errors"
	"golang.org/x/crypto/ssh"
	"io"
	"os"
	"strings"
	"testing"
)

func answers(s string) *input { return &input{lines: bufio.NewReader(strings.NewReader(s))} }
func TestSettings(t *testing.T) {
	if _, e := settings("short"); e == nil {
		t.Fatal("accepted short password")
	}
	const pw = "test only secret"
	b, e := settings(pw)
	if e != nil {
		t.Fatal(e)
	}
	z, e := gzip.NewReader(bytes.NewReader(b))
	if e != nil {
		t.Fatal(e)
	}
	tr := tar.NewReader(z)
	for _, f := range []string{"etc/shadow", "etc/config/boot_success"} {
		h, e := tr.Next()
		if e != nil || h.Name != f || h.Mode != 0600 {
			t.Fatal("bad settings entry", e)
		}
		v, _ := io.ReadAll(tr)
		if bytes.Contains(v, []byte(pw)) || !(strings.HasPrefix(string(v), "root:$6$rounds=100000$") || strings.Contains(string(v), "option armed '1'")) {
			t.Fatal("bad settings contents")
		}
	}
	if _, e := tr.Next(); e != io.EOF {
		t.Fatal("extra file")
	}
	if os.Getenv("E5_REHEARSE") == "1" {
		files, e := payload()
		if e != nil {
			t.Fatal(e)
		}
		for _, f := range append(files, file{"sysupgrade.tgz", b}) {
			if e = os.WriteFile("fixture/"+f.name, f.data, 0600); e != nil {
				t.Fatal(e)
			}
		}
		for _, v := range []struct{ mode, action, target string }{{"install", "check", "a"}, {"install", "apply", "a"}, {"install", "restart", "a"}, {"switch", "apply", "b"}, {"switch", "apply", "a"}, {"app", "check", "a"}, {"status", "check", "a"}} {
			content := "expected=" + v.target + "\n" + script(v.mode, v.action, append(files, file{"sysupgrade.tgz", b}))
			if e = os.WriteFile("fixture/"+v.mode+"-"+v.action+"-"+v.target, []byte(content), 0600); e != nil {
				t.Fatal(e)
			}
		}
		pub, _, e := ed25519.GenerateKey(rand.Reader)
		if e != nil {
			t.Fatal(e)
		}
		key, _ := ssh.NewPublicKey(pub)
		for _, op := range []string{"prepare", "restart"} {
			line := "expected=b\nowner=" + base64.StdEncoding.EncodeToString(key.Marshal()) + "\n"
			if e = os.WriteFile("fixture/install-"+op+"-b", []byte(line+script("install", op, nil)), 0600); e != nil {
				t.Fatal(e)
			}
		}
		if e = os.WriteFile("fixture/listener", []byte(listener), 0600); e != nil {
			t.Fatal(e)
		}
	}
}
func TestTransaction(t *testing.T) {
	for _, tc := range []string{"check", "cancel", "wrong", "staging", "lost", "success"} {
		t.Run(tc, func(t *testing.T) {
			calls, restarts := 0, 0
			run := func(cmd string, r io.Reader) (string, error) {
				calls++
				switch {
				case calls == 1:
					if tc == "wrong" {
						return "READY a", nil
					}
					return "READY b", nil
				case strings.Contains(cmd, "mktemp"):
					if tc == "staging" {
						return "/tmp/e5-install.x;bad", nil
					}
					return "/tmp/e5-install.123456", nil
				case strings.HasSuffix(cmd, "&& sh -s"):
					if tc == "lost" {
						return "", errors.New("disconnect")
					}
					return "SELECTED a", nil
				case cmd == "sh -s":
					restarts++
					return "RESTART", nil
				default:
					return "", nil
				}
			}
			input := "INSTALL\nfixture-password\nfixture-password\n"
			if tc == "cancel" {
				input = "no\n"
			}
			e := transaction(run, answers(input), "install", tc == "check", nil)
			if (e == nil) != (tc == "check" || tc == "success") || (restarts == 1) != (tc == "success") || (tc == "check" || tc == "wrong" || tc == "cancel") && calls != 1 {
				t.Fatal(tc, e, calls, restarts)
			}
		})
	}
}

func TestDamage(t *testing.T) {
	for _, data := range [][]byte{app, bundle} {
		n := len(data) / 2
		data[n] ^= 1
		_, err := payload()
		data[n] ^= 1
		if err == nil {
			t.Fatal("accepted corrupt payload")
		}
	}
}
