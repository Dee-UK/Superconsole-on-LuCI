//go:build !operatortool

package y5

// activateWebAdmin (on-device): the sqlite3 update runs locally. The root and
// database-presence checks the SSH path expressed as a remote `test` are done
// here in Go, and sqlite3 runs as a direct process with the SQL on stdin, so no
// password hash ever appears in a command line.

import (
	"errors"
	"os"
	"strings"
	"time"
)

func activateWebAdmin(cfg Config, sql []byte) error {
	if os.Geteuid() != 0 {
		return errors.New("changing the web-admin password requires the console to run as root")
	}
	if fi, err := os.Stat(webAdminDB); err != nil || fi.IsDir() {
		return errors.New("the web-admin database was not found on this device; this firmware may differ from the expected layout")
	}
	out, err := runExec(cfg, "sqlite3", []string{webAdminDB}, sql, 20*time.Second, true)
	if err != nil {
		return errors.New("webadmin update could not be confirmed; check that this firmware has the expected webadmin account before retrying")
	}
	if strings.TrimSpace(string(out)) != "webadmin-updated" {
		return errors.New("webadmin update did not return confirmation")
	}
	return nil
}
