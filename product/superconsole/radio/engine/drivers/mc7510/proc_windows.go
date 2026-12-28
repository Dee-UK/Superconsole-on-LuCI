//go:build operatortool && windows

package mc7510

import (
	"os/exec"
	"syscall"
)

// hideConsole stops child console programs (ssh.exe) from flashing a console
// window when y5ctl runs as a windowless GUI build.
func hideConsole(cmd *exec.Cmd) {
	const createNoWindow = 0x08000000
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: createNoWindow}
}
