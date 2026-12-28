//go:build operatortool

package mc7510

import (
	"encoding/json"
	"errors"
	"fmt"
	"modemctl/core"
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

func (d *driver) conf() Config   { d.mu.Lock(); defer d.mu.Unlock(); return d.cfg }
func shellQuote(s string) string { return "'" + strings.ReplaceAll(s, "'", `'"'"'`) + "'" }
func mustJSON(v any) []byte      { b, _ := json.MarshalIndent(v, "", "  "); return append(b, '\n') }
func validSSHHost(host string) bool {
	return host != "" && !strings.HasPrefix(host, "-") && !strings.ContainsAny(host, " \t\r\n\x00")
}

// OpenSSH parses -o values as configuration text even when exec passes one
// argument. Quote paths containing whitespace so they remain one filename.
func sshConfigPath(path string) string {
	if strings.ContainsAny(path, " \t\\\"") {
		return "\"" + strings.NewReplacer("\\", "\\\\", "\"", "\\\"").Replace(path) + "\""
	}
	return path
}
func sshArgs(cfg Config, remote string, timeout int) []string {
	args := []string{"-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=" + strconv.Itoa(timeout)}
	if cfg.scanDedicated {
		args = append(args, "-o", "ControlMaster=no", "-o", "ControlPath=none", "-o", "ServerAliveInterval=10", "-o", "ServerAliveCountMax=6")
	} else if controlPath := sshSessionPath(cfg); controlPath != "" {
		persist := "30"
		if cfg.scanControlPath != "" {
			persist = "60"
		}
		args = append(args, "-o", "ControlMaster=auto", "-o", "ControlPath="+sshConfigPath(controlPath), "-o", "ControlPersist="+persist, "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=2")
	}
	if cfg.SSHIdentity != "" {
		args = append(args, "-i", expandHome(cfg.SSHIdentity), "-o", "IdentitiesOnly=yes")
	}
	if cfg.SSHKnownHosts != "" {
		args = append(args, "-o", "UserKnownHostsFile="+sshConfigPath(expandHome(cfg.SSHKnownHosts)))
	}
	if cfg.SSHPort > 0 {
		args = append(args, "-p", strconv.Itoa(cfg.SSHPort))
	}
	if cfg.SSHLegacyRSA {
		args = append(args, "-o", "HostKeyAlgorithms=+ssh-rsa", "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa")
	}
	return append(args, "--", cfg.SSHHost, remote)
}
func insideDataDir(p string) (string, error) {
	abs, err := filepath.Abs(p)
	if err != nil {
		return "", err
	}
	root, err := filepath.EvalSymlinks(dataDir())
	if err != nil {
		return "", err
	}
	resolved, err := filepath.EvalSymlinks(abs)
	if err != nil {
		return "", err
	}
	rel, err := filepath.Rel(root, resolved)
	if err != nil || rel == ".." || strings.HasPrefix(rel, ".."+string(filepath.Separator)) {
		return "", errors.New("path is outside the MC7510 data folder")
	}
	return resolved, nil
}

// Absence is distinct from an SSH/permission failure; no failed cat is treated
// as permission to overwrite a package that we could not back up.
func readOptionalPackage(cfg Config, path string) ([]byte, error) {
	out, err := sshExec(cfg, "if test -e "+shellQuote(path)+"; then printf P; cat "+shellQuote(path)+"; else printf M; fi", nil, 30*time.Second, true)
	if err != nil {
		return nil, err
	}
	if string(out) == "M" {
		return nil, nil
	}
	if len(out) < 2 || out[0] != 'P' {
		return nil, errors.New("invalid package read response")
	}
	return out[1:], nil
}

func (d *driver) apiAccess(r *http.Request) (any, error) {
	cfg := d.conf()
	caps := map[string]any{"ssh": false, "sftp": false, "host": cfg.SSHHost, "identity": cfg.SSHIdentity}
	if cfg.SSHHost != "" {
		// Dropbear serves SFTP from /usr/libexec/sftp-server when present.
		out, err := sshExec(cfg, "id -u; [ -x /usr/libexec/sftp-server ] && echo sftp; true", nil, 15*time.Second, true)
		lines := strings.Fields(string(out))
		if err != nil {
			caps["error"] = err.Error()
		} else if len(lines) == 0 || lines[0] != "0" {
			caps["error"] = "Root SSH access is required"
		} else {
			caps["ssh"] = true
			caps["sftp"] = len(lines) > 1 && lines[1] == "sftp"
		}
	}
	d.mu.Lock()
	d.sftpChecked, d.sftpHost = true, cfg.SSHHost
	d.sftpAvailable, _ = caps["sftp"].(bool)
	d.mu.Unlock()
	return map[string]any{"caps": caps, "modem": hostOf(cfg.Router), "manual_only": true, "sftp_install": true, "ssh_port": cfg.SSHPort}, nil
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
	cfg := d.conf()
	cfg.SSHHost = strings.TrimSpace(req.Host)
	cfg.SSHIdentity = strings.TrimSpace(req.Identity)
	cfg.SSHKnownHosts = strings.TrimSpace(req.KnownHosts)
	if !validSSHHost(cfg.SSHHost) {
		return nil, errors.New("enter an SSH alias or root@address (without options or spaces)")
	}
	out, err := sshExec(cfg, "id -u", nil, 15*time.Second, true)
	if err != nil {
		return nil, err
	}
	if strings.TrimSpace(string(out)) != "0" {
		return nil, errors.New("root SSH access is required")
	}
	if _, err = wlAT(cfg, "ATI"); err != nil {
		return nil, fmt.Errorf("SSH connected, but modem AT service failed: %w", err)
	}
	d.mu.Lock()
	defer d.mu.Unlock()
	// Read the file under the same lock as password saves; preserve other fields.
	saved, err := loadConfigFileOrEmpty(d.cfgPath)
	if err != nil {
		return nil, err
	}
	saved.SSHHost, saved.SSHIdentity, saved.SSHKnownHosts = cfg.SSHHost, cfg.SSHIdentity, cfg.SSHKnownHosts
	if err = os.MkdirAll(filepath.Dir(d.cfgPath), 0700); err != nil {
		return nil, err
	}
	f, err := os.CreateTemp(filepath.Dir(d.cfgPath), ".ssh-config-*")
	if err != nil {
		return nil, err
	}
	defer os.Remove(f.Name())
	if _, err = f.Write(mustJSON(saved)); err != nil {
		f.Close()
		return nil, err
	}
	if err = f.Close(); err != nil {
		return nil, err
	}
	if err = os.Rename(f.Name(), d.cfgPath); err != nil {
		return nil, err
	}
	d.cfg.SSHHost, d.cfg.SSHIdentity, d.cfg.SSHKnownHosts = cfg.SSHHost, cfg.SSHIdentity, cfg.SSHKnownHosts
	return map[string]any{"ok": true, "message": "SSH connection verified and saved", "caps": map[string]any{"ssh": true}}, nil
}
