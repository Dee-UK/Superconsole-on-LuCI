package y5

import (
	"strings"
	"testing"
)

func TestTruncatedNRRXPath(t *testing.T) {
	for n := 1; n < 9; n++ {
		raw := `+EDMFAPP: 6,9,"NR PCC RX0",` + strings.TrimSuffix(strings.Repeat("-90,", n), ",")
		if _, err := parseRXPathReport(raw); err == nil {
			t.Fatalf("accepted %d fields", n)
		}
	}
}
