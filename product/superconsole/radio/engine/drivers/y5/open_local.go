package y5

import (
	"path/filepath"

	"modemctl/core"
)

// OpenLocal builds a Y5 driver configured to reach the modem's own web API on
// this device (router, e.g. https://192.168.0.1) and to authenticate as
// username (e.g. webadmin). It is used by the on-device console, which has no
// profile file; the SSH fields are irrelevant because the on-device transport
// runs commands locally. dataDir is a writable directory on the device (e.g.
// /data/y5console) where the web-API token, whitelist packages and scan results
// are kept — keeping them off the small root overlay. dialAddr fixes the TCP
// target for the web API (Host/SNI still come from router).
func OpenLocal(host core.Host, router, username, dataDir, dialAddr string) (core.Driver, error) {
	cfg, err := loadConfig("")
	if err != nil {
		return nil, err
	}
	if router != "" {
		cfg.Router = router
	}
	if username != "" {
		cfg.Username = username
	}
	cfg.VerifyTLS = false
	cfg.DialAddr = dialAddr
	if dataDir != "" {
		deviceDataDir = dataDir
		cfg.TokenCache = filepath.Join(dataDir, "token.json")
	}
	return &driver{host: host, cfgPath: "", cfgv: cfg, client: newClient(cfg)}, nil
}
