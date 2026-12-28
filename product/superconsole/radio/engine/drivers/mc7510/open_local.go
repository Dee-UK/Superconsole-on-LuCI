//go:build operatortool

package mc7510

import (
	"path/filepath"

	"modemctl/core"
)

// OpenLocal builds an MC7510 driver for the on-device console: it reaches the
// modem's own ubus web API on this device (router, e.g. http://192.168.254.1)
// and authenticates with the web-UI password. There is no profile file, and the
// SSH fields are unused because the on-device transport runs commands locally.
// dialAddr fixes the TCP target for the web API (Host/SNI still come from
// router); dataDir is a writable directory for the session cache.
func OpenLocal(host core.Host, router, dialAddr, dataDir string) (core.Driver, error) {
	nonInteractive = true
	cfg, err := loadConfig("")
	if err != nil {
		return nil, err
	}
	if router != "" {
		cfg.Router = router
	}
	cfg.DialAddr = dialAddr
	cfg.VerifyTLS = false
	if dataDir != "" {
		cfg.SessionCache = filepath.Join(dataDir, "session.json")
	}
	return &driver{cfgPath: "", host: host, cfg: cfg, client: newClient(cfg)}, nil
}
