package y5

import (
	"crypto/sha256"
	"encoding/hex"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// The staging script picks the first present library whose hash is accepted, refuses a modem
// with none, and stages the helper privately. Run through a real shell behind a fake ssh.
func TestStageSDKHelperSelectsVerifiedLibrary(t *testing.T) {
	bin := t.TempDir()
	if err := os.WriteFile(filepath.Join(bin, "ssh"), []byte("#!/bin/sh\nfor arg do remote=\"$arg\"; done\nexec sh -c \"$remote\"\n"), 0700); err != nil {
		t.Fatal(err)
	}
	t.Setenv("PATH", bin+string(os.PathListSeparator)+os.Getenv("PATH"))
	libs := t.TempDir()
	y5, e5 := filepath.Join(libs, "y5.so"), filepath.Join(libs, "e5.so")
	if err := os.WriteFile(y5, []byte("other firmware"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(e5, []byte("rg500l"), 0600); err != nil {
		t.Fatal(err)
	}
	sum := sha256.Sum256([]byte("rg500l"))
	saved := sdkLibraries
	defer func() { sdkLibraries = saved }()
	sdkLibraries = [][2]string{{y5, strings.Repeat("0", 64)}, {e5, hex.EncodeToString(sum[:])}}

	dir := filepath.Join(t.TempDir(), "stage")
	lib, err := stageSDKHelper(Config{}, dir, "celllock", []byte("helper"), "cell locks")
	if err != nil || lib != e5 {
		t.Fatalf("stage = %q, %v; want %q", lib, err, e5)
	}
	if st, err := os.Stat(filepath.Join(dir, "celllock")); err != nil || st.Mode().Perm() != 0700 {
		t.Fatalf("helper not staged 0700: %v %v", st, err)
	}
	sdkLibraries = [][2]string{{y5, strings.Repeat("0", 64)}}
	refused := filepath.Join(t.TempDir(), "s2")
	if _, err := stageSDKHelper(Config{}, refused, "scan", []byte("h"), "network scans"); err == nil || !strings.Contains(err.Error(), "no verified library for network scans") {
		t.Fatalf("expected unverified library refusal, got %v", err)
	}
	if _, err := os.Stat(filepath.Join(refused, "scan")); !os.IsNotExist(err) {
		t.Fatalf("helper must not be staged after refusal, stat error: %v", err)
	}
}
