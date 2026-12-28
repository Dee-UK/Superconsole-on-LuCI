//go:build operatortool

package y5

// Desktop-only "Add modem access" endpoints: the SSH/Dropbear bootstrap, LuCI
// proxy, manual SSH configuration and SFTP install. The on-device build ships
// none of this (routes_access_device.go), because it already runs on the modem.

import (
	"errors"
	"fmt"
	"net/http"
	"strings"
	"time"

	"modemctl/core"
)

func (d *driver) registerAccessRoutes(api func(path string, h func(r *http.Request) (any, error))) {
	api("/api/x/access", d.apiAccess)
	api("/api/x/access/start", d.apiAccessStart)
	api("/api/x/access/cancel", d.apiAccessCancel)
	api("/api/x/access/open-luci", func(r *http.Request) (any, error) {
		if err := core.RequirePOST(r); err != nil {
			return nil, err
		}
		d.accessMu.Lock()
		a, _ := d.access.(*accessSession)
		d.accessMu.Unlock()
		if a == nil || a.LuciURL == "" {
			return nil, errors.New("no LuCI proxy is running; start the setup first")
		}
		d.host.OpenURL(a.LuciURL)
		return map[string]any{"ok": true, "url": a.LuciURL}, nil
	})
	api("/api/x/access/sftp", func(r *http.Request) (any, error) {
		if err := core.RequirePOST(r); err != nil {
			return nil, err
		}
		if err := installSFTP(d.conf()); err != nil {
			return nil, err
		}
		d.probeCaps(true)
		return map[string]any{"ok": true, "message": "SFTP installed: /usr/libexec/sftp-server (OpenSSH 10.5p1)"}, nil
	})
	api("/api/x/access/manual", d.apiAccessManual)
}

func (d *driver) apiAccess(r *http.Request) (any, error) {
	caps := d.probeCaps(r.URL.Query().Get("refresh") == "1")
	d.accessMu.Lock()
	a := d.access
	d.accessMu.Unlock()
	var snap map[string]any
	if a != nil {
		snap = a.snapshot()
	}
	cfg := d.conf()
	out := map[string]any{"caps": caps, "session": snap, "modem": routerIP(cfg)}
	if lan, err := lanIPFor(routerIP(cfg)); err == nil {
		out["lan_ip"] = lan
	} else {
		out["lan_error"] = err.Error()
	}
	return out, nil
}

func (d *driver) apiAccessStart(r *http.Request) (any, error) {
	var req struct {
		Unit  string `json:"unit"`
		SFTP  bool   `json:"sftp"`
		LanIP string `json:"lan_ip"`
	}
	if err := core.DecodeBody(r, &req); err != nil {
		return nil, err
	}
	d.accessMu.Lock()
	if d.access != nil {
		d.access.stop()
	}
	d.accessMu.Unlock()
	a, err := startAccessSession(d.conf(), d.cfgPath, req.Unit, req.LanIP, req.SFTP)
	if err != nil {
		return nil, err
	}
	d.accessMu.Lock()
	d.access = a
	d.accessMu.Unlock()
	return a.snapshot(), nil
}

func (d *driver) apiAccessCancel(r *http.Request) (any, error) {
	if err := core.RequirePOST(r); err != nil {
		return nil, err
	}
	d.accessMu.Lock()
	defer d.accessMu.Unlock()
	a, _ := d.access.(*accessSession)
	if a != nil {
		a.stop()
		a.mu.Lock()
		if a.Stage != "verified" {
			a.Stage = "cancelled"
		}
		a.mu.Unlock()
		a.event("Setup cancelled; stopped serving install files")
	}
	return map[string]any{"ok": true}, nil
}

func (d *driver) apiAccessManual(r *http.Request) (any, error) {
	var req struct {
		Host       string `json:"host"`
		Identity   string `json:"identity"`
		KnownHosts string `json:"known_hosts"`
	}
	if err := core.DecodeBody(r, &req); err != nil {
		return nil, err
	}
	c := d.conf()
	c.SSHHost, c.SSHIdentity, c.SSHKnownHosts = strings.TrimSpace(req.Host), strings.TrimSpace(req.Identity), strings.TrimSpace(req.KnownHosts)
	if c.SSHHost == "" {
		return nil, errors.New("enter an SSH host (an ~/.ssh/config alias such as y5-1, or root@192.168.0.1)")
	}
	caps := probeAccess(c)
	if !caps.SSH {
		return nil, fmt.Errorf("could not connect: %s", caps.Error)
	}
	path, err := saveConfigSSH(d.cfgPath, c.SSHHost, c.SSHIdentity, c.SSHKnownHosts)
	if err != nil {
		return nil, err
	}
	d.setConf(func(x *Config) { x.SSHHost, x.SSHIdentity, x.SSHKnownHosts = c.SSHHost, c.SSHIdentity, c.SSHKnownHosts })
	d.accessMu.Lock()
	d.caps, d.capsAt = &caps, time.Now()
	d.accessMu.Unlock()
	return map[string]any{"ok": true, "message": "Connected and saved to " + path, "caps": caps}, nil
}
