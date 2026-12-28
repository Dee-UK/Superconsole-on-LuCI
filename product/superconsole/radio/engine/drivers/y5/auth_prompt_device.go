//go:build !operatortool

package y5

import "errors"

// promptPassword: the on-device engine never prompts. Under rpcd stdin is never a
// terminal, so the heritage implementation always returned this same error there.
func promptPassword(router, username string) (string, error) {
	return "", errors.New("no terminal available; set Y5_PASSWORD or run: y5ctl login --save-password")
}
