//go:build operatortool

package mc7510

import (
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

func TestSFTPSetupShellSyntax(t *testing.T) {
	for _, s := range []string{mcSFTPInit, mcSFTPInstallScript("/tmp/staged file's server")} {
		cmd := exec.Command("sh", "-n")
		cmd.Stdin = strings.NewReader(s)
		if out, err := cmd.CombinedOutput(); err != nil {
			t.Fatalf("%v: %s", err, out)
		}
	}
}

func TestSFTPServicePreservesHelpersAndExistingServer(t *testing.T) {
	root := t.TempDir()
	lib := filepath.Join(root, "libexec")
	drop := filepath.Join(root, "dropbear")
	tmp := filepath.Join(root, "tmp")
	for _, p := range []string{lib, drop} {
		if e := os.MkdirAll(p, 0700); e != nil {
			t.Fatal(e)
		}
	}
	server := []byte("#!/bin/sh\n[ \"$1\" = -Q ] && [ \"$2\" = requests ]\n")
	if e := os.WriteFile(filepath.Join(drop, "sftp-server"), server, 0755); e != nil {
		t.Fatal(e)
	}
	if e := os.WriteFile(filepath.Join(lib, "cgi-io"), []byte("original helper"), 0644); e != nil {
		t.Fatal(e)
	}
	script := strings.NewReplacer("/tmp/modemctl-libexec", tmp, "/etc/dropbear", drop, "/usr/libexec", lib).Replace(mcSFTPInit)
	// Emulate the bind mount in a private fixture; no privileged mounts or device writes.
	shim := "\nmount() { cp -R \"$2/.\" \"$3/\"; }\nstat() { echo \"$3\"; }\nstart\n"
	run := func() {
		t.Helper()
		c := exec.Command("sh")
		c.Stdin = strings.NewReader(script + shim)
		if out, e := c.CombinedOutput(); e != nil {
			t.Fatalf("%v: %s", e, out)
		}
	}
	run()
	if b, e := os.ReadFile(filepath.Join(lib, "cgi-io")); e != nil || string(b) != "original helper" {
		t.Fatal("stock helper changed", e)
	}
	if b, e := os.ReadFile(filepath.Join(lib, "sftp-server")); e != nil || string(b) != string(server) {
		t.Fatal("SFTP not exposed", e)
	}
	// An independently present working server must not be overwritten on restart.
	custom := append(append([]byte{}, server...), []byte("# existing implementation\n")...)
	if e := os.WriteFile(filepath.Join(lib, "sftp-server"), custom, 0755); e != nil {
		t.Fatal(e)
	}
	run()
	if b, _ := os.ReadFile(filepath.Join(lib, "sftp-server")); string(b) != string(custom) {
		t.Fatal("existing SFTP overwritten")
	}
}
