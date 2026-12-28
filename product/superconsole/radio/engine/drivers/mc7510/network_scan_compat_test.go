//go:build operatortool

package mc7510

import (
	"os"
	"os/exec"
	"strings"
	"testing"
)

func TestScanReviewedBinaryPairs(t *testing.T) {
	for _, tc := range []struct {
		name, daemon, ubox, mipc string
		pass                     bool
	}{
		{"P35", scanNWInfoP35Hash, scanUboxP35Hash, scanMIPCHash, true},
		{"P38", scanNWInfoHash, scanUboxP38Hash, scanMIPCHash, true},
		{"crossed daemon", scanNWInfoHash, scanUboxP35Hash, scanMIPCHash, false},
		{"changed event loop", scanNWInfoP35Hash, "changed", scanMIPCHash, false},
		{"changed MIPC", scanNWInfoP35Hash, scanUboxP35Hash, "changed", false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			script := `sha256sum() { case "$1" in
 /usr/bin/zte_topsw_nwinfo) printf '%s  %s\n' "$DAEMON" "$1" ;;
 /usr/lib/libmipc_msg.so) printf '%s  %s\n' "$MIPC" "$1" ;;
 /lib/libubox.so.20210516) printf '%s  %s\n' "$UBOX" "$1" ;;
 *) exit 9 ;;
esac; }
` + scanCompatibilityCommand()
			c := exec.Command("sh")
			c.Stdin = strings.NewReader(script)
			c.Env = append(os.Environ(), "DAEMON="+tc.daemon, "UBOX="+tc.ubox, "MIPC="+tc.mipc)
			out, err := c.CombinedOutput()
			if (err == nil) != tc.pass {
				t.Fatalf("pass=%v error=%v output=%s", tc.pass, err, out)
			}
		})
	}
}
