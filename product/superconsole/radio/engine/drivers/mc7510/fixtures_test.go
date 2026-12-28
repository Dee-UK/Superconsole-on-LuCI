//go:build operatortool

package mc7510

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"testing"
)

// The captures in testdata/ stay out of Git (see testdata.lock.json). A missing
// or altered capture fails the whole run: skipping would hide lost coverage.
func TestMain(m *testing.M) {
	raw, err := os.ReadFile("testdata.lock.json")
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	var lock struct {
		Files map[string]string `json:"files"`
	}
	if err := json.Unmarshal(raw, &lock); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	for name, want := range lock.Files {
		b, err := os.ReadFile("testdata/" + name)
		sum := sha256.Sum256(b)
		if err != nil || hex.EncodeToString(sum[:]) != want {
			fmt.Fprintf(os.Stderr, "fixture %s missing or altered; run scripts/restore-mc7510-fixtures.py\n", name)
			os.Exit(1)
		}
	}
	os.Exit(m.Run())
}
