//go:build !operatortool

package y5

// On-device partition backup. core/backup.go drives this with shell command
// strings; the bulk image read ("cat /dev/<dev>") runs as a direct process so
// the multi-gigabyte binary stream never passes through a shell, while the
// short inventory/browse scripts keep using the shell.

import (
	"context"
	"fmt"
	"io"
	"modemctl/core"
	"os/exec"
	"regexp"
)

var reCatDevice = regexp.MustCompile(`^cat (/dev/[A-Za-z0-9._/-]+)$`)

func (d *driver) BackupStream() (core.RemoteStream, error) {
	cfg := d.conf()
	return func(ctx context.Context, command string, out io.Writer) error {
		var cmd *exec.Cmd
		if m := reCatDevice.FindStringSubmatch(command); m != nil {
			cmd = tp.command(ctx, cfg, "cat", []string{m[1]})
		} else {
			cmd = tp.shell(ctx, cfg, command)
		}
		cmd.Stdout = out
		var diagnostic core.SSHDiagnostic
		cmd.Stderr = &diagnostic
		if err := cmd.Run(); err != nil {
			if ctx.Err() != nil {
				return ctx.Err()
			}
			return fmt.Errorf("partition read failed: %w: %s", err, diagnostic.String())
		}
		return nil
	}, nil
}
