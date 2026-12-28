//go:build operatortool

package mc7510

import (
	"os"
	"path/filepath"
	"runtime"
	"testing"
)

func TestSSHSessionIsolation(t *testing.T) {
	if runtime.GOOS == "windows" {
		t.Skip("Unix control sockets")
	}
	cfg := Config{SSHHost: "root@192.168.254.1", SSHPort: 2222, SSHIdentity: "/tmp/unit-A/key", SSHKnownHosts: "/tmp/unit-A/known_hosts", SSHLegacyRSA: true}
	path := sshSessionPath(cfg)
	if path == "" || path != sshSessionPath(cfg) {
		t.Fatal("missing or unstable session path")
	}
	if len(path)+17 > 103 {
		t.Fatal("control path exceeds macOS Unix socket limit including OpenSSH suffix", path)
	}
	info, err := os.Stat(filepath.Dir(path))
	if err != nil || info.Mode().Perm() != 0700 {
		t.Fatalf("socket directory is not private: %v %v", info, err)
	}
	other := cfg
	other.SSHIdentity = "/tmp/unit-B/key"
	if path == sshSessionPath(other) {
		t.Fatal("different unit identities share a connection")
	}
	other = cfg
	other.SSHKnownHosts = "/tmp/unit-B/known_hosts"
	if path == sshSessionPath(other) {
		t.Fatal("different trust files share a connection")
	}
	other = cfg
	other.SSHPort = 22
	if path == sshSessionPath(other) {
		t.Fatal("different ports share a connection")
	}
	other = cfg
	other.scanControlPath = "/tmp/dedicated-scan"
	if sshSessionPath(other) != other.scanControlPath {
		t.Fatal("scan lost its dedicated session")
	}
}
