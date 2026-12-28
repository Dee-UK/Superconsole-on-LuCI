package crypt

import (
	"os/exec"
	"strings"
	"testing"
)

// openssl is an independent implementation of both formats.
func TestAgainstOpenSSL(t *testing.T) {
	if _, err := exec.LookPath("openssl"); err != nil {
		t.Skip("no openssl")
	}
	for _, password := range []string{"a", "twelve chars", "exactly sixteen!", "Grüße aus dem Süden", strings.Repeat("long password ", 9)} {
		for name, got := range map[string]string{"-1": MD5(password, "Ab3./xyz"), "-6": SHA512(password, "Ab3./xyzAb3./xyz", 5000)} {
			salt := "Ab3./xyz"
			if name == "-6" {
				salt = "rounds=5000$Ab3./xyzAb3./xyz"
			}
			cmd := exec.Command("openssl", "passwd", name, "-salt", salt, "-stdin")
			cmd.Stdin = strings.NewReader(password + "\n")
			want, err := cmd.Output()
			if err != nil {
				t.Skip("this openssl cannot make ", name, " hashes")
			}
			if strings.TrimSpace(string(want)) != got {
				t.Errorf("%s %q: got %s, openssl says %s", name, password, got, want)
			}
		}
	}
}

func TestSalt(t *testing.T) {
	if a, b := Salt(16), Salt(16); len(a) != 16 || a == b {
		t.Errorf("salts %q and %q", a, b)
	}
}
