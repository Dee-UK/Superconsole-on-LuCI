package y5

import (
	"crypto/md5" // Required by the Y5 firmware's web authentication database.
	"errors"
	"fmt"
	"net/http"
	"os"

	"modemctl/core"
)

func webAdminSQL(password string) ([]byte, error) {
	if len(password) < 8 || len(password) > 32 {
		return nil, errors.New("use a password of 8–32 printable ASCII characters")
	}
	for _, c := range password {
		if c < 32 || c > 126 {
			return nil, errors.New("use a password of 8–32 printable ASCII characters")
		}
	}
	hash := fmt.Sprintf("%x", md5.Sum([]byte(password)))
	// Refuse unfamiliar accounts before any persistent update. SQLite rolls back
	// on error/connection close; .bail prevents execution continuing after errors.
	return []byte(fmt.Sprintf(`.bail on
.timeout 5000
BEGIN IMMEDIATE;
CREATE TEMP TABLE webadmin_check (ok INTEGER CHECK (ok = 1));
INSERT INTO webadmin_check VALUES ((SELECT COUNT(*) = 1 FROM users WHERE username = 'webadmin'));
INSERT INTO webadmin_check VALUES ((SELECT COUNT(*) = 1 FROM users WHERE id = 2 AND username = 'webadmin' AND roletype = 'root'));
UPDATE users SET password = '%s', firstlogin = 0, hadchangepasswd = 1 WHERE id = 2 AND username = 'webadmin' AND roletype = 'root';
INSERT INTO webadmin_check VALUES (changes() = 1);
INSERT INTO webadmin_check VALUES ((SELECT COUNT(*) = 1 FROM users WHERE id = 2 AND password = '%s' AND firstlogin = 0 AND hadchangepasswd = 1));
COMMIT;
SELECT 'webadmin-updated';
`, hash, hash)), nil
}

const webAdminDB = "/data/turin/mifi_config.sqlite"

func (d *driver) apiWebAdmin(r *http.Request) (any, error) {
	var req struct {
		Password string `json:"password"`
		Confirm  string `json:"confirm"`
	}
	if err := core.DecodeBody(r, &req); err != nil {
		return nil, err
	}
	if req.Password != req.Confirm {
		return nil, errors.New("passwords do not match")
	}
	sql, err := webAdminSQL(req.Password)
	if err != nil {
		return nil, err
	}
	if err = activateWebAdmin(d.conf(), sql); err != nil {
		return nil, err
	}
	d.webAdminChanged()
	return map[string]any{"ok": true, "message": "Webadmin password set. Sign in to the modem’s web interface as webadmin using your chosen password."}, nil
}

// Updating the firmware credential invalidates our independent sessions too.
// Clear the old password and token before exposing success to any client.
func (d *driver) webAdminChanged() {
	d.mu.Lock()
	d.client.token = ""
	d.setConf(func(c *Config) { c.Password = "" })
	cfg := d.conf()
	if cfg.TokenCache != "" {
		_ = os.Remove(expandHome(cfg.TokenCache))
	}
	if host, ok := d.host.(interface{ InvalidateSessions() }); ok {
		host.InvalidateSessions()
	}
	d.mu.Unlock()
}
