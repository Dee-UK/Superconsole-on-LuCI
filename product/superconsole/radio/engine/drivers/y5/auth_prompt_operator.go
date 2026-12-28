//go:build operatortool

package y5

import (
	"errors"
	"fmt"
	"os"
	"strings"

	"golang.org/x/term"
)

// promptPassword asks for the router password on the operator's terminal.
func promptPassword(router, username string) (string, error) {
	if !term.IsTerminal(int(os.Stdin.Fd())) {
		return "", errors.New("no terminal available; set Y5_PASSWORD or run: y5ctl login --save-password")
	}
	fmt.Fprintf(os.Stderr, "Password for %s at %s: ", username, router)
	b, err := term.ReadPassword(int(os.Stdin.Fd()))
	fmt.Fprintln(os.Stderr)
	return strings.TrimSpace(string(b)), err
}
