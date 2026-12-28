//go:build operatortool

package mc7510

import (
	"crypto/sha256"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"sync"
)

var sshSessionDir struct {
	sync.Once
	path string
}

// Reuse an authenticated connection briefly instead of opening a new TCP
// connection for every AT query. Keep sockets private and isolate different
// modem identities/trust files. Scans retain their own cancellable session.
func sshSessionPath(cfg Config) string {
	if cfg.scanControlPath != "" {
		return cfg.scanControlPath
	}
	// Windows OpenSSH does not support Unix-domain control sockets.
	if runtime.GOOS == "windows" {
		return ""
	}
	sshSessionDir.Do(func() {
		// OpenSSH appends a random suffix while creating the socket. macOS
		// per-user temporary paths are too long for its Unix socket limit.
		sshSessionDir.path, _ = os.MkdirTemp("/tmp", "mc7510-ssh-")
	})
	if sshSessionDir.path == "" {
		return ""
	}
	fingerprint := strings.Join([]string{cfg.SSHHost, fmt.Sprint(cfg.SSHPort), expandHome(cfg.SSHIdentity), expandHome(cfg.SSHKnownHosts), fmt.Sprint(cfg.SSHLegacyRSA)}, "\x00")
	sum := sha256.Sum256([]byte(fingerprint))
	return filepath.Join(sshSessionDir.path, fmt.Sprintf("%x", sum[:12]))
}

// OpenSSH emits this advisory on successful legacy-server connections too.
// Keep it out of the command-failure summary, preserving all actual errors
// (including host-key, authentication and connection failures).
func sshFailureDetail(stderr string, err error) string {
	var lines []string
	for _, line := range strings.Split(strings.ReplaceAll(stderr, "\r\n", "\n"), "\n") {
		line = strings.TrimSpace(line)
		switch line {
		case "", "** WARNING: connection is not using a post-quantum key exchange algorithm.",
			"** This session may be vulnerable to \"store now, decrypt later\" attacks.",
			"** The server may need to be upgraded. See https://openssh.com/pq.html":
			continue
		}
		lines = append(lines, line)
	}
	detail := strings.Join(lines, "\n")
	if detail == "" {
		return fmt.Sprintf("Remote SSH command failed: %v (no command diagnostic was returned)", err)
	}
	return fmt.Sprintf("SSH command failed: %s (%v)", detail, err)
}
