//go:build operatortool

package mc7510

import (
	"crypto/sha256"
	_ "embed"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

// version is the CLI's own release version, unrelated to the modem/router
// firmware versions it talks to.
const version = "1.0.6"

// zeroSession is the ubus placeholder token sent before a session exists.
const zeroSession = "00000000000000000000000000000000"

//go:embed mc7510ctl.json
var defaultConfig []byte

// Config holds the router connection and credential settings. It is loaded
// from the embedded default, then overlaid by an external JSON file: an
// explicit --config path, or (if none is given) ~/.config/mc7510ctl/config.json
// when that file exists.
type Config struct {
	scanDedicated   bool   // isolated SSH connection for long native scans; never persisted
	sessionScope    string // canonical config path; isolates web sessions per saved modem
	scanControlPath string // private connection reuse for one scan; never persisted
	SSHPort         int    `json:"ssh_port,omitempty"`
	SSHLegacyRSA    bool   `json:"ssh_legacy_rsa,omitempty"`
	SSHHost         string `json:"ssh_host,omitempty"`
	SSHIdentity     string `json:"ssh_identity,omitempty"`
	SSHKnownHosts   string `json:"ssh_known_hosts,omitempty"`
	Router          string `json:"router"`
	DialAddr        string `json:"dial_addr,omitempty"` // fixed TCP address for the web API (Host/SNI stay from Router)
	VerifyTLS       bool   `json:"verify_tls"`
	Timeout         int    `json:"timeout"`
	PasswordEnv     string `json:"password_env"`
	SessionEnv      string `json:"session_env"`
	SessionCache    string `json:"session_cache"`
	// Password, when set, lets authenticate() skip both the environment
	// variable lookup and the interactive prompt. It is stored in cleartext
	// in the config file (written with mode 0600) -- see README "Persistent
	// login" for the tradeoffs. Prefer `mc7510ctl login --save-password` over
	// hand-editing this field, so the value never appears in shell history.
	Password string `json:"password,omitempty"`
}

type Globals struct {
	config, router      string
	apply, yes, jsonOut bool
	fresh, forceAuth    bool
	savePassword        bool
	timeout             int
}

// defaultConfigPath returns the conventional per-user config location,
// auto-loaded when --config is not given. Returns "" if the home directory
// cannot be determined.
func defaultConfigPath() string {
	home, err := os.UserHomeDir()
	if err != nil {
		return ""
	}
	return filepath.Join(home, ".config", "mc7510ctl", "config.json")
}

func loadConfig(path string) (Config, error) {
	var cfg Config
	if err := json.Unmarshal(defaultConfig, &cfg); err != nil {
		return cfg, err
	}
	if path == "" {
		if candidate := defaultConfigPath(); candidate != "" {
			if _, err := os.Stat(candidate); err == nil {
				path = candidate
			}
		}
	}
	if path != "" {
		b, err := os.ReadFile(path)
		if err != nil {
			return cfg, err
		}
		if err := json.Unmarshal(b, &cfg); err != nil {
			return cfg, err
		}
	}
	if cfg.Timeout <= 0 {
		cfg.Timeout = 10
	}
	if path != "" {
		scope, err := filepath.Abs(expandHome(path))
		if err != nil {
			return cfg, err
		}
		cfg.sessionScope = scope
		if canonical, e := filepath.EvalSymlinks(cfg.sessionScope); e == nil {
			cfg.sessionScope = canonical
		}
	}
	return cfg, nil
}

// loadConfigFileOrEmpty is like loadConfig but tolerates a missing file,
// returning just the embedded defaults. Used by saveConfigPassword so the
// first `login --save-password` run can create the file from scratch.
func loadConfigFileOrEmpty(path string) (Config, error) {
	var cfg Config
	if err := json.Unmarshal(defaultConfig, &cfg); err != nil {
		return cfg, err
	}
	b, err := os.ReadFile(path)
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return cfg, nil
		}
		return cfg, err
	}
	if err := json.Unmarshal(b, &cfg); err != nil {
		return cfg, err
	}
	return cfg, nil
}

// saveConfigPassword writes password into the config file at path (or the
// default config path if path is empty), preserving whatever else that file
// already contains. It creates the file and its parent directory if needed,
// always with owner-only permissions. Returns the path actually written.
func saveConfigPassword(path, password string) (string, error) {
	if path == "" {
		path = defaultConfigPath()
		if path == "" {
			return "", errors.New("cannot determine home directory for default config path")
		}
	}
	cfg, err := loadConfigFileOrEmpty(path)
	if err != nil {
		return "", err
	}
	cfg.Password = password
	if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil {
		return "", err
	}
	b, err := json.MarshalIndent(cfg, "", "  ")
	if err != nil {
		return "", err
	}
	if err := os.WriteFile(path, b, 0600); err != nil {
		return "", err
	}
	return path, nil
}

// Two units can have the same address and legacy session_cache value. Neither
// is a physical identity: scope cached tokens/cookies by profile and SSH trust.
// Leave manually constructed configs unchanged (e.g. standalone integrations).
func sessionCachePath(cfg Config) string {
	if cfg.sessionScope == "" || cfg.SessionCache == "" {
		return cfg.SessionCache
	}
	base := expandHome(cfg.SessionCache)
	identity := strings.Join([]string{cfg.sessionScope, strings.TrimRight(cfg.Router, "/"), expandHome(cfg.SSHIdentity), expandHome(cfg.SSHKnownHosts), cfg.SSHHost, fmt.Sprint(cfg.SSHPort)}, "\x00")
	sum := sha256.Sum256([]byte(identity))
	return filepath.Join(filepath.Dir(base), "profiles", fmt.Sprintf("%x", sum[:12]), filepath.Base(base))
}
