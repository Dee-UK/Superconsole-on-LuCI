//go:build operatortool

package mc7510

import (
	"errors"
	"fmt"
	"modemctl/core"
	"net/http"
	"sync"
	"time"
)

var wlToggleMu sync.Mutex

// Read the feature independently of package inspection, so disabling remains
// possible even when a package is missing or invalid.
func (d *driver) apiWLEnabled(r *http.Request) (any, error) {
	cfg := d.conf()
	read := func() (bool, error) {
		text, err := wlAT(cfg, wlAT909Query)
		if err != nil {
			return false, err
		}
		return feature909On(text)
	}
	if r.Method == http.MethodGet {
		on, err := read()
		return map[string]any{"enabled": on}, err
	}
	var req struct {
		Enabled *bool `json:"enabled"`
		Reboot  bool  `json:"reboot"`
	}
	if err := core.DecodeBody(r, &req); err != nil {
		return nil, err
	}
	if req.Enabled == nil || !req.Reboot {
		return nil, errors.New("enabled and reboot confirmation are required")
	}
	wlToggleMu.Lock()
	defer wlToggleMu.Unlock()
	err := core.SetWhitelistEnabled(*req.Enabled, read, func() error {
		st, err := liveState(cfg)
		if err != nil {
			return err
		}
		if st.OndiskPackageCombos == 0 || st.PackageSBPID == nil || *st.PackageSBPID != st.ActiveSBPID {
			return errors.New("deploy a non-empty whitelist for the active operator before enabling it")
		}
		return assertProfile(cfg, st.ActiveSBPID)
	}, func(on bool) error {
		value := 0
		if on {
			value = 1
		}
		_, err := wlAT(cfg, fmt.Sprintf(`AT+ESBP=5,"%s",%d`, wlFeature909, value))
		return err
	})
	if err != nil {
		return nil, err
	}
	// Return before the connection drops. Do not retry a changing request if the
	// acknowledgement is lost: the setting may already have been saved.
	_, err = sshExec(cfg, `(sleep 2; reboot) </dev/null >/dev/null 2>&1 &`, nil, 15*time.Second, true)
	if err != nil {
		return nil, fmt.Errorf("whitelist setting saved and verified, but reboot could not be confirmed; reboot the modem manually: %w", err)
	}
	return map[string]any{"enabled": *req.Enabled, "message": "Whitelist setting saved and verified. Modem reboot requested; reconnect and check the modem after it restarts."}, nil
}
