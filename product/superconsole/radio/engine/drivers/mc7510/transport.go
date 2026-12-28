//go:build operatortool

package mc7510

// transport is the single point where the MC7510 driver reaches the modem's
// operating system: SSH on the desktop app, direct local execution in the
// on-device console build (tag "mc7510device"). Same design as the Y5 driver's
// transport.go — an *exec.Cmd factory so every call site shares one
// construction point, and the SSH implementation reproduces the prior ssh
// invocations exactly (no desktop behavioural change).

import (
	"bytes"
	"context"
	"fmt"
	"os/exec"
	"strings"
	"time"
)

type transport interface {
	command(ctx context.Context, cfg Config, prog string, args []string) *exec.Cmd
	shell(ctx context.Context, cfg Config, script string) *exec.Cmd
	local() bool
}

// tp is the active transport. Desktop default is SSH; transport_device.go flips
// it to the local transport in its init().
var tp transport = sshTransport{}

type sshTransport struct{}

func (sshTransport) local() bool { return false }

func (sshTransport) command(ctx context.Context, cfg Config, prog string, args []string) *exec.Cmd {
	cmd := exec.CommandContext(ctx, "ssh", sshArgs(cfg, joinRemote(prog, args), 8)...)
	hideConsole(cmd)
	return cmd
}

func (sshTransport) shell(ctx context.Context, cfg Config, script string) *exec.Cmd {
	cmd := exec.CommandContext(ctx, "ssh", sshArgs(cfg, script, 8)...)
	hideConsole(cmd)
	return cmd
}

func joinRemote(prog string, args []string) string {
	parts := make([]string, 0, len(args)+1)
	parts = append(parts, shellQuote(prog))
	for _, a := range args {
		parts = append(parts, shellQuote(a))
	}
	return strings.Join(parts, " ")
}

// runExec runs prog directly with args and optional stdin (no shell on-device).
func runExec(cfg Config, prog string, args []string, stdin []byte, timeout time.Duration, check bool) ([]byte, error) {
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	return runCaptured(ctx, tp.command(ctx, cfg, prog, args), stdin, timeout, check)
}

func runCaptured(ctx context.Context, cmd *exec.Cmd, stdin []byte, timeout time.Duration, check bool) ([]byte, error) {
	if stdin != nil {
		cmd.Stdin = bytes.NewReader(stdin)
	}
	var stdout, stderr bytes.Buffer
	cmd.Stdout = &stdout
	cmd.Stderr = &stderr
	err := cmd.Run()
	if ctx.Err() == context.DeadlineExceeded {
		return stdout.Bytes(), fmt.Errorf("command timed out after %s", timeout)
	}
	if check && err != nil {
		return stdout.Bytes(), fmt.Errorf("command failed: %s", strings.TrimSpace(stderr.String()+" "+err.Error()))
	}
	return stdout.Bytes(), nil
}
