package y5

import (
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

type TokenFile struct {
	Format   string `json:"format"`
	Router   string `json:"router"`
	Username string `json:"username"`
	Token    string `json:"token"`
	Expires  int64  `json:"expires"`
}

func (c *Client) login(user, pass string) (string, error) {
	env, err := c.request("POST", loginEP, map[string]string{"username": user, "password": pass})
	if err != nil {
		return "", err
	}
	d, err := asMap(env.Data)
	if err != nil {
		return "", err
	}
	tok := field(d, "Authorization")
	if tok == "-" || tok == "" {
		return "", errors.New("login succeeded but no Authorization token was returned")
	}
	c.token = tok
	return tok, nil
}

func tokenExpiry(tok string) int64 {
	parts := strings.Split(tok, ".")
	if len(parts) < 2 {
		return 0
	}
	s := parts[1] + strings.Repeat("=", (4-len(parts[1])%4)%4)
	b, err := base64.URLEncoding.DecodeString(s)
	if err != nil {
		return 0
	}
	var m map[string]any
	if json.Unmarshal(b, &m) != nil {
		return 0
	}
	switch x := m["exp"].(type) {
	case float64:
		return int64(x)
	case string:
		v, _ := strconv.ParseInt(x, 10, 64)
		return v
	default:
		return 0
	}
}

func tokenExpiryText(tok string) string {
	x := tokenExpiry(tok)
	if x == 0 {
		return "unknown expiry"
	}
	return time.Unix(x, 0).Local().Format("2006-01-02 15:04:05 MST")
}

func readToken(path, router, user string) string {
	b, err := os.ReadFile(expandHome(path))
	if err != nil {
		return ""
	}
	var t TokenFile
	if json.Unmarshal(b, &t) != nil || t.Router != router || t.Username != user || t.Token == "" {
		return ""
	}
	// Prefer the JWT exp claim; fall back to the cached Expires field.
	exp := tokenExpiry(t.Token)
	if exp == 0 {
		exp = t.Expires
	}
	// Reject tokens at or past expiry (30s skew) so we re-login with the
	// saved password instead of round-tripping a dead Authorization header.
	if exp > 0 && time.Now().Unix() >= exp-30 {
		return ""
	}
	return t.Token
}

func saveToken(path, router, user, tok string) error {
	p := expandHome(path)
	if err := os.MkdirAll(filepath.Dir(p), 0700); err != nil {
		return err
	}
	b, _ := json.MarshalIndent(TokenFile{
		Format:   "y5ctl-token-v1",
		Router:   router,
		Username: user,
		Token:    tok,
		Expires:  tokenExpiry(tok),
	}, "", "  ")
	b = append(b, '\n')
	tmp := p + ".tmp"
	if err := os.WriteFile(tmp, b, 0600); err != nil {
		return err
	}
	return os.Rename(tmp, p)
}

// resolvePassword returns a password from, in order: PasswordEnv, the config
// file's stored Password, or (only if neither is set) an interactive prompt.
func resolvePassword(cfg Config) (string, error) {
	if password := os.Getenv(cfg.PasswordEnv); password != "" {
		return password, nil
	}
	if cfg.Password != "" {
		return cfg.Password, nil
	}
	return promptPassword(cfg.Router, cfg.Username)
}

func passwordSource(cfg Config) string {
	if os.Getenv(cfg.PasswordEnv) != "" {
		return "env"
	}
	if cfg.Password != "" {
		return "config"
	}
	return "prompt"
}

func authenticate(c *Client, cfg Config, fresh bool) error {
	if !fresh && c.token != "" {
		return nil
	}
	if !fresh {
		if tok := os.Getenv(cfg.TokenEnv); tok != "" {
			c.token = tok
			return nil
		}
		if tok := readToken(cfg.TokenCache, cfg.Router, cfg.Username); tok != "" {
			c.token = tok
			return nil
		}
	}
	c.token = ""
	src := passwordSource(cfg)
	password, err := resolvePassword(cfg)
	if err != nil {
		return err
	}
	tok, err := c.login(cfg.Username, password)
	if err != nil {
		return err
	}
	if err := saveToken(cfg.TokenCache, cfg.Router, cfg.Username, tok); err != nil {
		fmt.Fprintf(os.Stderr, "warning: login succeeded but caching the token failed: %v\n", err)
	}
	// Interactive login (or explicit `login`) is noisy; silent refresh from a
	// saved password/env just refreshes the token cache.
	if src == "prompt" {
		fmt.Printf("Login successful; token expires %s.\n", tokenExpiryText(tok))
		fmt.Fprintln(os.Stderr, "Tip: run 'y5ctl login --save-password' once to avoid future prompts.")
	}
	return nil
}

// loginAndSavePassword forces a fresh interactive password prompt, logs in,
// and persists the password to the config file (mode 0600).
func loginAndSavePassword(c *Client, cfg Config, configPath string) error {
	password, err := promptPassword(cfg.Router, cfg.Username)
	if err != nil {
		return err
	}
	tok, err := c.login(cfg.Username, password)
	if err != nil {
		return err
	}
	if err := saveToken(cfg.TokenCache, cfg.Router, cfg.Username, tok); err != nil {
		fmt.Fprintf(os.Stderr, "warning: login succeeded but caching the token failed: %v\n", err)
	}
	savedPath, err := saveConfigPassword(configPath, password)
	if err != nil {
		return fmt.Errorf("login succeeded, but saving the password failed: %w", err)
	}
	// Keep the in-memory config in sync so the rest of this process can use it.
	cfg.Password = password
	fmt.Println("authenticated session cached")
	fmt.Println("Password saved to", savedPath)
	fmt.Printf("Login successful; token expires %s.\n", tokenExpiryText(tok))
	fmt.Fprintln(os.Stderr, "This file stores your router password in cleartext, readable only by you (mode 0600). Anyone who can read it can fully control this modem.")
	return nil
}

func ensureAuthenticated(c *Client, cfg Config, g Globals) error {
	if err := authenticate(c, cfg, g.fresh); err != nil {
		return err
	}
	if _, err := c.getMap(deviceEP); errors.Is(err, errAuthentication) {
		fmt.Fprintln(os.Stderr, "The router rejected the existing token; logging in again.")
		c.token = ""
		return authenticate(c, cfg, true)
	} else if err != nil {
		// Non-auth errors (offline radio pages etc.) are fine for ensure;
		// callers that need deviceinfo will fail themselves.
		return nil
	}
	return nil
}
