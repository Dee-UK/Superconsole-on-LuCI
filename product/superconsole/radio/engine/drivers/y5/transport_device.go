//go:build !operatortool

package y5

// On-device transport: the console runs on the Y5 itself, so modem OS commands
// execute directly as local processes rather than over SSH. Single programs run
// without a shell (requirement: prefer direct execution over `sh -c`); only
// genuinely multi-step shell scripts go through `sh -c`.

import (
	"context"
	"os/exec"
)

type localTransport struct{}

func (localTransport) local() bool { return true }

func (localTransport) command(ctx context.Context, _ Config, prog string, args []string) *exec.Cmd {
	cmd := exec.CommandContext(ctx, prog, args...)
	hideConsole(cmd)
	return cmd
}

func (localTransport) shell(ctx context.Context, _ Config, script string) *exec.Cmd {
	cmd := exec.CommandContext(ctx, "sh", "-c", script)
	hideConsole(cmd)
	return cmd
}

func init() { tp = localTransport{} }
