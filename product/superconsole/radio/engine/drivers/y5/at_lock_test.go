package y5

import (
	"context"
	"os"
	"os/exec"
	"testing"
)

type captureATTransport struct{}

func (captureATTransport) local() bool { return true }
func (captureATTransport) command(ctx context.Context, _ Config, _ string, _ []string) *exec.Cmd {
	return exec.CommandContext(ctx, "cat")
}
func (captureATTransport) shell(ctx context.Context, _ Config, _ string) *exec.Cmd {
	return exec.CommandContext(ctx, "false")
}
func TestNativeATLockScript(t *testing.T) {
	old := tp
	tp = captureATTransport{}
	defer func() { tp = old }()
	script, err := sshAT(Config{}, "AT+CSQ")
	if err != nil {
		t.Fatal(err)
	}
	// Emitted script is executed by the native socket/lock integration harness.
	if dest := os.Getenv("SC_AT_LOCK_SCRIPT"); dest != "" {
		if err := os.WriteFile(dest, []byte(script), 0600); err != nil {
			t.Fatal(err)
		}
	}
	if len(script) == 0 {
		t.Fatal("missing native AT program")
	}
}
