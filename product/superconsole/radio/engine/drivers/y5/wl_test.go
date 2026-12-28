package y5

import (
	"bytes"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestExpandMatchesLive20(t *testing.T) {
	got, err := expandList([]string{"1-3-7-8", "1-3-7-20"}, 2, 1)
	if err != nil || !equalStrings(got, wlExpected20) {
		t.Fatalf("expander regression: %v %v", got, err)
	}
}

// TestRoundTrip rebuilds every valid package found under Y5WL_PACKAGES
// (default: the saved Three whitelist backup) and requires byte identity.
func TestRoundTrip(t *testing.T) {
	root := os.Getenv("Y5WL_PACKAGES")
	if root == "" {
		root = "../../outputs/whitelists"
	}
	n := 0
	_ = filepath.Walk(root, func(p string, fi os.FileInfo, err error) error {
		if err != nil || fi.IsDir() || !strings.HasSuffix(p, ".mcfopota") {
			return nil
		}
		b, _ := os.ReadFile(p)
		info, err := validatePackage(b)
		if err != nil || info.SBPID == nil {
			return nil
		}
		var re []byte
		if info.ClearBytes == wlFieldArrayBytes {
			re, err = buildClearPackage(b[:100], *info.SBPID)
		} else {
			re, err = buildPackage(strings.Join(info.Combinations, ";"), b[:100], *info.SBPID)
		}
		if err != nil || !bytes.Equal(re, b) {
			t.Errorf("%s: round-trip mismatch (%v)", p, err)
		}
		n++
		return nil
	})
	if n == 0 {
		t.Skip("no packages found")
	}
	t.Logf("%d package(s) round-tripped byte-identically", n)
}
