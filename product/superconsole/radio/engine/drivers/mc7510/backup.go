//go:build operatortool

package mc7510

import (
	"context"
	"fmt"
	"io"
	"modemctl/core"
	"os/exec"
)

func (d *driver) BackupStream() (core.RemoteStream, error) {
	cfg := d.conf()
	return func(ctx context.Context, command string, out io.Writer) error {
		args := append([]string{"-o", "StrictHostKeyChecking=yes", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3"}, sshArgs(cfg, command, 8)...)
		cmd := exec.CommandContext(ctx, "ssh", args...)
		hideConsole(cmd)
		cmd.Stdout = out
		var diagnostic core.SSHDiagnostic
		cmd.Stderr = &diagnostic
		if err := cmd.Run(); err != nil {
			if ctx.Err() != nil {
				return ctx.Err()
			}
			return fmt.Errorf("partition SSH read failed: %w: %s", err, diagnostic.String())
		}
		return nil
	}, nil
}
