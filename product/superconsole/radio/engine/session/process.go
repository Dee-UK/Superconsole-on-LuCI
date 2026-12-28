package session

import (
	"context"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"syscall"
)

// ProcessFailure preserves process outcome without exposing argv, credentials,
// raw stderr or a partial SDK reply through the public session error.
type ProcessFailure struct {
	Kind   string
	Exit   int
	Signal int
	err    error
}

func (f *ProcessFailure) Error() string {
	return fmt.Sprintf("process %s (exit=%d signal=%d)", f.Kind, f.Exit, f.Signal)
}
func (f *ProcessFailure) Unwrap() error { return f.err }

func ClassifyProcessFailure(err, contextError error) *ProcessFailure {
	f := &ProcessFailure{Kind: "execution", Exit: -1, err: err}
	if errors.Is(contextError, context.DeadlineExceeded) || errors.Is(err, context.DeadlineExceeded) {
		f.Kind = "timeout"
		return f
	}
	if errors.Is(err, os.ErrNotExist) || errors.Is(err, os.ErrPermission) {
		f.Kind = "unavailable"
		return f
	}
	var status *exec.ExitError
	if errors.As(err, &status) {
		f.Kind, f.Exit = "exit", status.ExitCode()
		if wait, ok := status.Sys().(syscall.WaitStatus); ok && wait.Signaled() {
			f.Kind, f.Signal = "signal", int(wait.Signal())
		}
	}
	return f
}
