package y5

import (
	_ "embed"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
)

// version is the CLI release version.
const version = "3.3.7"

const defaultRouter = "https://192.168.0.1"

//go:embed y5ctl.json
var defaultConfig []byte

// Config holds router connection, credential, and SSH settings.
type Config struct {
	Router        string                         `json:"router"`
	VerifyTLS     bool                           `json:"verify_tls"`
	Timeout       int                            `json:"timeout"`
	Username      string                         `json:"username"`
	TokenEnv      string                         `json:"token_env"`
	PasswordEnv   string                         `json:"password_env"`
	TokenCache    string                         `json:"token_cache"`
	TuneDuration  float64                        `json:"tune_duration"`
	TuneInterval  float64                        `json:"tune_interval"`
	SSHHost       string                         `json:"ssh_host"`
	DialAddr      string                         `json:"dial_addr,omitempty"` // fixed TCP address for the web API (Host/SNI stay from Router)
	SSHIdentity   string                         `json:"ssh_identity,omitempty"`
	SSHKnownHosts string                         `json:"ssh_known_hosts,omitempty"`
	Password      string                         `json:"password,omitempty"`
	Factory       map[string][]string            `json:"factory"`
	Presets       map[string]map[string][]string `json:"presets"`
}

// Globals are CLI-wide flags shared by every command.
type Globals struct {
	config, router, username string
	apply, yes, jsonOut      bool
	fresh, forceAuth         bool
	savePassword             bool
	timeout                  int
}

func defaultConfigPath() string {
	home, err := os.UserHomeDir()
	if err != nil {
		return ""
	}
	return filepath.Join(home, ".config", "y5ctl", "config.json")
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
	if cfg.Router == "" {
		cfg.Router = defaultRouter
	}
	if cfg.Timeout <= 0 {
		cfg.Timeout = 20
	}
	if cfg.Username == "" {
		cfg.Username = "admin"
	}
	if cfg.TokenEnv == "" {
		cfg.TokenEnv = "Y5_TOKEN"
	}
	if cfg.PasswordEnv == "" {
		cfg.PasswordEnv = "Y5_PASSWORD"
	}
	if cfg.TokenCache == "" {
		cfg.TokenCache = "~/.cache/y5ctl/token.json"
	}
	if cfg.SSHHost == "" {
		cfg.SSHHost = "y5-1"
	}
	if cfg.TuneDuration <= 0 {
		cfg.TuneDuration = 60
	}
	if cfg.TuneInterval <= 0 {
		cfg.TuneInterval = 1
	}
	return cfg, nil
}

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

// saveConfigPassword writes password into the config file (mode 0600).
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
