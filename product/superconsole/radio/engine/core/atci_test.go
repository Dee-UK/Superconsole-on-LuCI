package core

import (
	"fmt"
	"strings"
	"testing"
	"time"
)

func TestATCIScriptBoundsAndEscapes(t *testing.T) {
	for _, bad := range []string{"", "echo test", "ATI\rAT+CFUN=1", "AT\nI", "AT\x00X", "AT+X=é", strings.Repeat("A", 16385)} {
		if _, e := ATCIScript(bad); e == nil {
			t.Fatalf("accepted %q", bad)
		}
	}
	s, e := ATCIScript(`AT+X="quote\\value"`)
	if e != nil {
		t.Fatal(e)
	}
	for _, want := range []string{`/dev/adb_atci_socket`, `rcvtimeo`, `65536`, `assert(complete`, `\"quote\\\\value\"`} {
		if !strings.Contains(s, want) {
			t.Fatal("missing", want)
		}
	}
}

func TestATCIOperatorScanTimeout(t *testing.T) {
	for _, tc := range []struct {
		cmd     string
		seconds int
	}{
		{"AT+COPS=?", 180}, {" at+cops=? ", 180}, {"AT+COPS?", 8}, {"ATI", 8}, {"AT+COPS=0", 8},
	} {
		if got := ATResponseTimeout(tc.cmd); got != time.Duration(tc.seconds)*time.Second {
			t.Fatalf("%s: %v", tc.cmd, got)
		}
		script, err := ATCIScript(tc.cmd)
		if err != nil {
			t.Fatal(err)
		}
		want := fmt.Sprintf("rcvtimeo\",%d)", tc.seconds)
		if !strings.Contains(script, want) {
			t.Fatalf("missing %s", want)
		}
	}
}
