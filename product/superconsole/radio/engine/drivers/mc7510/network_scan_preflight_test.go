//go:build operatortool

package mc7510

import (
	"errors"
	"os"
	"os/exec"
	"strings"
	"testing"
)

func TestScanPreflightDiagnostics(t *testing.T) {
	for _, tc := range []struct {
		name, lte, nr, attached, failedPings, message string
		pass                                          bool
	}{
		{"LTE", "1", "0", "1", "0", "", true},
		{"SA", "0", "1", "1", "0", "", true},
		{"not registered", "0", "0", "1", "0", "not registered", false},
		{"not attached", "1", "0", "0", "0", "not attached", false},
		{"unreachable", "1", "0", "1", "3", "cannot reach", false},
		{"transient packet loss", "1", "0", "1", "1", "", true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			script := `ubus() { case "$*" in
 *C5GREG*) printf '+C5GREG: 0,%s\nOK\n' "$NR" ;;
 *CEREG*) printf '+CEREG: 0,%s\nOK\n' "$LTE" ;;
 *CGATT*) printf '+CGATT: %s\nOK\n' "$ATTACHED" ;;
 *) return 9 ;;
 esac; }
count=0
ping() { count=$((count+1)); test "$count" -gt "$FAILED_PINGS"; }
sleep() { :; }
cat() { printf 'test-boot-id\n'; }
` + scanBaselineCommand()
			c := exec.Command("sh")
			c.Stdin = strings.NewReader(script)
			c.Env = append(os.Environ(), "LTE="+tc.lte, "NR="+tc.nr, "ATTACHED="+tc.attached, "FAILED_PINGS="+tc.failedPings)
			b, e := c.CombinedOutput()
			if (e == nil) != tc.pass {
				t.Fatalf("err=%v output=%s", e, b)
			}
			if tc.pass && strings.TrimSpace(string(b)) != "test-boot-id" {
				t.Fatalf("bad boot readback: %s", b)
			}
			if !tc.pass && (!strings.Contains(string(b), tc.message) || !strings.Contains(string(b), "no scan started")) {
				t.Fatalf("missing useful failure: %s", b)
			}
		})
	}
}

func TestSSHFailureDoesNotBlameNonfatalAdvisory(t *testing.T) {
	advisory := "** WARNING: connection is not using a post-quantum key exchange algorithm.\r\n** This session may be vulnerable to \"store now, decrypt later\" attacks.\r\n** The server may need to be upgraded. See https://openssh.com/pq.html\r\n"
	for _, detail := range []string{"", "The modem is not registered on LTE or 5G SA; no scan started", "Host key verification failed.", "Permission denied (publickey).", "WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!"} {
		got := sshFailureDetail(advisory+detail, errors.New("exit status 1"))
		if strings.Contains(got, "post-quantum") || strings.Contains(got, "decrypt later") {
			t.Fatalf("advisory masked failure: %s", got)
		}
		if detail != "" && !strings.Contains(got, detail) {
			t.Fatalf("lost real failure: %s", got)
		}
		if detail == "" && !strings.Contains(got, "no command diagnostic") {
			t.Fatal(got)
		}
	}
}

func TestScanGuardianAcceptsSARecovery(t *testing.T) {
	source := string(scanGuardian)
	start := strings.Index(source, "healthy() {")
	end := strings.Index(source, "\necho \"guardian started")
	if start < 0 || end < start {
		t.Fatal("guardian health function not found")
	}
	for _, tc := range []struct {
		name, lte, nr, attached string
		pass                    bool
	}{
		{"LTE recovery", "1", "0", "1", true},
		{"SA recovery", "0", "1", "1", true},
		{"no registration", "0", "0", "1", false},
		{"no attachment", "0", "1", "0", false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			script := `at() { case "$1" in
 *C5GREG*) printf '+C5GREG: 0,%s\nOK\n' "$NR" ;;
 *CEREG*) printf '+CEREG: 0,%s\nOK\n' "$LTE" ;;
 *CGATT*) printf '+CGATT: %s\nOK\n' "$ATTACHED" ;;
 esac; }
ping() { return 0; }
` + source[start:end] + "\nhealthy\n"
			c := exec.Command("sh")
			c.Stdin = strings.NewReader(script)
			c.Env = append(os.Environ(), "LTE="+tc.lte, "NR="+tc.nr, "ATTACHED="+tc.attached)
			b, e := c.CombinedOutput()
			if (e == nil) != tc.pass {
				t.Fatalf("err=%v output=%s", e, b)
			}
		})
	}
}
