package crypt

import (
	"fmt"
	"os/exec"
	"strings"
	"testing"
)

// openssl is an independent implementation of the format.
func TestAgainstOpenSSL(t *testing.T) {
	if _, err := exec.LookPath("openssl"); err != nil {
		t.Skip("no openssl")
	}
	for _, password := range []string{"a", "twelve chars", "exactly sixteen!", "Grüße aus dem Süden", strings.Repeat("long password ", 9)} {
		for _, rounds := range []int{5000, 100000} {
			got := SHA512(password, "Ab3./xyzAb3./xyz", rounds)
			salt := fmt.Sprintf("rounds=%d$Ab3./xyzAb3./xyz", rounds)
			cmd := exec.Command("openssl", "passwd", "-6", "-salt", salt, "-stdin")
			cmd.Stdin = strings.NewReader(password + "\n")
			want, err := cmd.Output()
			if err != nil {
				t.Skip("this openssl cannot make SHA-512-crypt hashes")
			}
			if strings.TrimSpace(string(want)) != got {
				t.Errorf("hash differs from openssl at %d rounds", rounds)
			}
		}
	}
}

func TestSalt(t *testing.T) {
	if a, b := Salt(16), Salt(16); len(a) != 16 || a == b {
		t.Errorf("salts %q and %q", a, b)
	}
}
