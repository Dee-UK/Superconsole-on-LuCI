//go:build !operatortool

package y5

import (
	"crypto/sha256"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// These run with `go test ./drivers/y5/` (the default on-device build) on any POSIX host; they
// exercise the on-device local transport (direct exec, shell, stdin, staging).

func TestLocalTransportDirectExec(t *testing.T) {
	if _, ok := tp.(localTransport); !ok {
		t.Fatalf("device build did not select localTransport, got %T", tp)
	}
	out, err := runExec(Config{}, "cat", nil, []byte("payload-bytes"), 5*time.Second, true)
	if err != nil {
		t.Fatalf("cat stdin: %v", err)
	}
	if string(out) != "payload-bytes" {
		t.Fatalf("direct exec stdin round-trip: %q", out)
	}
}

func TestLocalTransportArgsNotShellInterpreted(t *testing.T) {
	// A direct exec must pass the argument literally, with no shell expansion:
	// a value containing $(...) and spaces must survive unchanged.
	danger := "a b $(touch /tmp/should-not-exist-ever) ; rm -rf x"
	out, err := runExec(Config{}, "printf", []string{"%s", danger}, nil, 5*time.Second, true)
	if err != nil {
		t.Fatalf("printf: %v", err)
	}
	if string(out) != danger {
		t.Fatalf("argument was altered by the shell: %q != %q", out, danger)
	}
}

func TestLocalTransportShellCheck(t *testing.T) {
	if _, err := sshExec(Config{}, "echo $((20+2))", nil, 5*time.Second, true); err != nil {
		t.Fatalf("shell arithmetic: %v", err)
	}
	if _, err := sshExec(Config{}, "exit 3", nil, 5*time.Second, true); err == nil {
		t.Fatal("check=true should surface a non-zero exit as an error")
	}
	if _, err := sshExec(Config{}, "exit 3", nil, 5*time.Second, false); err != nil {
		t.Fatalf("check=false must not error on non-zero exit: %v", err)
	}
}

func TestLocalTransportTimeout(t *testing.T) {
	_, err := sshExec(Config{}, "sleep 5", nil, 200*time.Millisecond, true)
	if err == nil || !strings.Contains(err.Error(), "timed out") {
		t.Fatalf("expected timeout error, got %v", err)
	}
}

// TestLocalHelperStaging mirrors the native-helper lifecycle (cell-lock / scan):
// stage a binary into a private dir with mode 0700 via the shell path, then
// execute it directly, then clean up — all through the transport.
func TestLocalHelperStaging(t *testing.T) {
	root := t.TempDir()
	dir := filepath.Join(root, "modemctl-stage")
	helper := []byte("#!/bin/sh\necho OK staged $1\n")
	stage := "set -e; umask 077; mkdir " + dir + "; cat > " + dir + "/h; chmod 700 " + dir + "/h"
	if _, err := sshExec(Config{}, stage, helper, 10*time.Second, true); err != nil {
		t.Fatalf("stage: %v", err)
	}
	info, err := os.Stat(filepath.Join(dir, "h"))
	if err != nil {
		t.Fatalf("stat staged helper: %v", err)
	}
	if perm := info.Mode().Perm(); perm != 0o700 {
		t.Fatalf("staged helper permissions = %o, want 700", perm)
	}
	out, err := runExec(Config{}, filepath.Join(dir, "h"), []string{"token"}, nil, 10*time.Second, true)
	if err != nil {
		t.Fatalf("exec helper: %v", err)
	}
	if strings.TrimSpace(string(out)) != "OK staged token" {
		t.Fatalf("helper output: %q", out)
	}
	if _, err := sshExec(Config{}, "rm -f "+dir+"/h; rmdir "+dir, nil, 5*time.Second, true); err != nil {
		t.Fatalf("cleanup: %v", err)
	}
	if _, err := os.Stat(dir); !os.IsNotExist(err) {
		t.Fatalf("staging dir not cleaned up: %v", err)
	}
}

func TestNativeScanLibrarySelection(t *testing.T) {
	if _, err := exec.LookPath("sha256sum"); err != nil {
		t.Skip("staging uses the target's sha256sum")
	}
	root := t.TempDir()
	lib := filepath.Join(root, "libmipc_msg.so")
	if err := os.WriteFile(lib, []byte("compatible"), 0600); err != nil {
		t.Fatal(err)
	}
	digest := fmt.Sprintf("%x", sha256.Sum256([]byte("compatible")))
	choices := [][2]string{{lib, "wrong"}, {lib, digest}}
	if _, err := stageLibraryHelper(Config{}, filepath.Join(root, "refused"), "scan", []byte("stub"), "scan", choices[:1]); err == nil {
		t.Fatal("accepted unknown library")
	}
	if got, err := stageLibraryHelper(Config{}, filepath.Join(root, "accepted"), "scan", []byte("stub"), "scan", choices); err != nil || got != lib {
		t.Fatalf("compatible library %q: %v", got, err)
	}
}
