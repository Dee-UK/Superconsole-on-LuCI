//go:build operatortool

package mc7510

import (
	"os/exec"
	"strings"
	"testing"
)

func TestKnownHostsPathWithSpaces(t *testing.T) {
	ssh, err := exec.LookPath("ssh")
	if err != nil {
		t.Skip("OpenSSH unavailable")
	}
	path := "/tmp/Application Support/Modem Control/known_hosts"
	args := sshArgs(Config{SSHHost: "root@127.0.0.1", SSHKnownHosts: path}, "true", 1)
	found := false
	for _, arg := range args {
		if arg == `UserKnownHostsFile="`+path+`"` {
			found = true
		}
	}
	if !found {
		t.Fatal("missing configuration-level quoting", args)
	}
	args = append([]string{"-G", "-F", "/dev/null"}, args...)
	out, err := exec.Command(ssh, args...).CombinedOutput()
	if err != nil {
		t.Fatalf("OpenSSH config parse: %v: %s", err, out)
	}
	// Ensure OpenSSH accepts the quoted option and preserves the path.
	if !strings.Contains(string(out), "userknownhostsfile "+path+"\n") {
		t.Fatalf("known-hosts path was split by OpenSSH: %s", out)
	}
}
