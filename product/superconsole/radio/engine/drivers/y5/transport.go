package y5

// transport is the single point where the Y5 driver reaches the modem's
// operating system. On the desktop app it runs commands over SSH; the
// on-device build (the default; operator tooling uses tag "operatortool") overrides it with direct local execution.
//
// The abstraction is an *exec.Cmd factory so that every call site — buffered
// reads, streamed binary reads (partition backup), and long-lived bidirectional
// processes (network scan) — shares one construction point without the
// transport having to re-implement each I/O pattern. The desktop (SSH)
// implementation reproduces the exact ssh invocations used before this
// abstraction existed, so it carries no behavioural change.

import (
	"bytes"
	"context"
	"fmt"
	"os/exec"
	"strings"
	"time"
)

// transport builds unstarted commands that run on the modem.
type transport interface {
	// command runs prog directly with args (no shell interpretation).
	command(ctx context.Context, cfg Config, prog string, args []string) *exec.Cmd
	// shell runs a shell command line (sh -c locally; the remote shell over SSH).
	shell(ctx context.Context, cfg Config, script string) *exec.Cmd
	// local reports whether commands run on this machine (true on-device).
	local() bool
}

// tp is the active transport. Desktop default is SSH; transport_device.go
// flips it to the local transport in its init().
var tp transport = sshTransport{}

// ---------------------------------------------------------------- SSH (desktop)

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

// joinRemote shell-quotes a program and its arguments into one remote command
// line. ssh concatenates multiple remote arguments with spaces before handing
// them to the login shell, so `ssh host 'cat' '/dev/x'` is equivalent to the
// previous `ssh host "cat '/dev/x'"` forms the call sites used to build by hand.
func joinRemote(prog string, args []string) string {
	parts := make([]string, 0, len(args)+1)
	parts = append(parts, shellQuote(prog))
	for _, a := range args {
		parts = append(parts, shellQuote(a))
	}
	return strings.Join(parts, " ")
}

// ---------------------------------------------------------------- primitives

// runExec runs prog directly with args and optional stdin, returning raw
// (binary-safe) stdout. This is the direct-execution counterpart of sshExec;
// on-device it avoids a shell entirely.
func runExec(cfg Config, prog string, args []string, stdin []byte, timeout time.Duration, check bool) ([]byte, error) {
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	cmd := tp.command(ctx, cfg, prog, args)
	return runCaptured(ctx, cmd, stdin, timeout, check)
}

// runCaptured runs a prepared command with optional stdin, capturing stdout and
// stderr, with the timeout/error semantics shared by sshExec and runExec.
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

// LocalTransportEnabled prevents an incorrectly built device entrypoint from using SSH.
func LocalTransportEnabled() bool { return tp.local() }
