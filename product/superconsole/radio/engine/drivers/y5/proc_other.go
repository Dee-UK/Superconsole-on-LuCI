//go:build !windows

package y5

import "os/exec"

// hideConsole is a no-op outside Windows.
func hideConsole(cmd *exec.Cmd) {}
