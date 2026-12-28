//go:build operatortool

package y5

import (
	"bytes"
	"context"
	"errors"
	"os/exec"
	"strings"
	"time"
)

// activateWebAdmin (desktop): the sqlite3 update runs on the modem over SSH.
// Only the hash travels over SSH stdin — no password/hash in command arguments,
// local configuration, logs, or returned diagnostics.
func activateWebAdmin(cfg Config, sql []byte) error {
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	remote := `test "$(id -u)" = 0 && test -f ` + webAdminDB + ` && sqlite3 ` + webAdminDB
	args := append([]string{"-o", "StrictHostKeyChecking=yes"}, sshArgs(cfg, remote, 8)...)
	cmd := exec.CommandContext(ctx, "ssh", args...)
	hideConsole(cmd)
	cmd.Stdin = bytes.NewReader(sql)
	var out bytes.Buffer
	cmd.Stdout = &out
	if err := cmd.Run(); err != nil {
		return errors.New("webadmin update could not be confirmed; check SSH and that this firmware has the expected webadmin account before retrying")
	}
	if strings.TrimSpace(out.String()) != "webadmin-updated" {
		return errors.New("webadmin update did not return confirmation")
	}
	return nil
}
