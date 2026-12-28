//go:build !operatortool

package y5

import (
	"fmt"
	"os"
)

// Main is stubbed in the on-device console build: that binary serves the web
// console and never dispatches the legacy y5ctl command-line interface.
func Main(args []string, configPath string) int {
	fmt.Fprintln(os.Stderr, "the y5ctl command-line interface is not part of the on-device console build")
	return 2
}
