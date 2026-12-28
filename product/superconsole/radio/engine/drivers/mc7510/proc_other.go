//go:build operatortool && !windows

package mc7510

import "os/exec"

// hideConsole is a no-op outside Windows.
func hideConsole(cmd *exec.Cmd) {}
