//go:build operatortool

package mc7510

import (
	"crypto/rand"
	"crypto/rsa"
	"crypto/sha256"
	"crypto/x509"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"encoding/pem"
	"errors"
	"fmt"
	"modemctl/core"
	"net/http"
	"net/http/cookiejar"
	"os"
	"path/filepath"
	"strings"
	"time"

	"golang.org/x/term"
)

func sha256Upper(value string) string {
	sum := sha256.Sum256([]byte(value))
	return strings.ToUpper(hex.EncodeToString(sum[:]))
}

func loginHash(password, salt string) string {
	return sha256Upper(sha256Upper(password) + salt)
}

func (c *Client) login(password string) (string, error) {
	c.token = zeroSession
	c.http.Jar, _ = cookiejar.New(nil)
	info, err := c.call("zwrt_web", "web_login_info", nil)
	if err != nil {
		return "", err
	}
	salt := value(info, "zte_web_sault")
	if salt == "" {
		return "", errors.New("router did not return a login salt")
	}
	result, err := c.call("zwrt_web", "web_login", map[string]any{"password": loginHash(password, salt)})
	if err != nil {
		return "", err
	}
	if value(result, "result") != "0" {
		return "", errors.New("login rejected")
	}
	token := value(result, "ubus_rpc_session")
	if token == "" {
		return "", errors.New("login succeeded without a session token")
	}
	c.token = token
	if err := c.establishEncryption(); err != nil {
		return "", fmt.Errorf("post-login security handshake: %w", err)
	}
	// The native UI builds and sends its authenticated status loop before a
	// user can enter Developer Options. Prime the session in the same way.
	if _, err := c.call("zwrt_router.api", "router_get_status", nil); err != nil {
		return "", fmt.Errorf("authenticated session validation: %w", err)
	}
	if _, err := c.call("zwrt_web", "web_info", nil); err != nil {
		return "", fmt.Errorf("developer-option state check: %w", err)
	}
	time.Sleep(500 * time.Millisecond)
	if err := c.developerLogin(password); err != nil {
		return "", fmt.Errorf("developer-option login: %w", err)
	}
	return token, nil
}

func (c *Client) developerLogin(password string) error {
	info, err := c.call("zwrt_web", "web_login_info", nil)
	if err != nil {
		return err
	}
	salt := value(info, "zte_web_sault")
	if salt == "" {
		return errors.New("router did not return a developer-login salt")
	}
	result, err := retryOnBusy(func() (map[string]any, error) {
		return c.call("zwrt_web", "web_developer_option_login", map[string]any{"password": loginHash(password, salt)})
	})
	if err != nil {
		return err
	}
	if value(result, "result") != "0" {
		return errors.New("password rejected by Developer Options")
	}
	return nil
}

func parseRSAPublicKey(raw string) (*rsa.PublicKey, error) {
	der := []byte(nil)
	if block, _ := pem.Decode([]byte(raw)); block != nil {
		der = block.Bytes
	} else {
		// B04 returns a valid PEM key compressed onto one line, without
		// line breaks after the BEGIN marker or before the END marker.
		compact := strings.TrimSpace(raw)
		for _, marker := range []string{
			"-----BEGIN PUBLIC KEY-----", "-----END PUBLIC KEY-----",
			"-----BEGIN RSA PUBLIC KEY-----", "-----END RSA PUBLIC KEY-----",
			"-----BEGIN CERTIFICATE-----", "-----END CERTIFICATE-----",
		} {
			compact = strings.ReplaceAll(compact, marker, "")
		}
		compact = strings.Join(strings.Fields(compact), "")
		var err error
		der, err = base64.StdEncoding.DecodeString(compact)
		if err != nil {
			return nil, errors.New("router returned an invalid RSA public key")
		}
	}
	if parsed, err := x509.ParsePKIXPublicKey(der); err == nil {
		if key, ok := parsed.(*rsa.PublicKey); ok {
			return key, nil
		}
	}
	if key, err := x509.ParsePKCS1PublicKey(der); err == nil {
		return key, nil
	}
	if cert, err := x509.ParseCertificate(der); err == nil {
		if key, ok := cert.PublicKey.(*rsa.PublicKey); ok {
			return key, nil
		}
	}
	return nil, errors.New("router public key is not RSA")
}

func (c *Client) establishEncryption() error {
	response, err := c.call("zwrt_web", "web_crt_get", nil)
	if err != nil {
		return err
	}
	publicKey, err := parseRSAPublicKey(value(response, "result"))
	if err != nil {
		return err
	}
	randomKey := make([]byte, 32)
	if _, err := rand.Read(randomKey); err != nil {
		return err
	}
	// The Web UI generates 32 random bytes, hex-encodes them, then uses
	// JSEncrypt (RSA PKCS#1 v1.5) to register that session key.
	encrypted, err := rsa.EncryptPKCS1v15(rand.Reader, publicKey, []byte(hex.EncodeToString(randomKey)))
	if err != nil {
		return err
	}
	_, err = c.call("zwrt_web", "web_http_enstr_set", map[string]any{"web_enstr": base64.StdEncoding.EncodeToString(encrypted)})
	return err
}

func expandHome(path string) string {
	if strings.HasPrefix(path, "~/") {
		home, _ := os.UserHomeDir()
		return filepath.Join(home, path[2:])
	}
	return path
}

func loadSession(path, router string) (Session, error) {
	var session Session
	b, err := os.ReadFile(expandHome(path))
	if err != nil {
		return session, err
	}
	if err := json.Unmarshal(b, &session); err != nil {
		return session, err
	}
	if strings.TrimRight(session.Router, "/") != strings.TrimRight(router, "/") {
		return session, errors.New("cached session belongs to another router")
	}
	if session.Token == "" {
		return session, errors.New("cached session is empty")
	}
	return session, nil
}

type Session struct {
	Router  string            `json:"router"`
	Token   string            `json:"token"`
	SavedAt int64             `json:"saved_at"`
	Cookies map[string]string `json:"cookies,omitempty"`
}

func saveSession(path string, session Session) error {
	path = expandHome(path)
	if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil {
		return err
	}
	b, err := json.MarshalIndent(session, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(path, b, 0600)
}

func (c *Client) sessionCookies() map[string]string {
	req, err := http.NewRequest(http.MethodGet, c.router+"/", nil)
	if err != nil || c.http.Jar == nil {
		return nil
	}
	cookies := map[string]string{}
	for _, cookie := range c.http.Jar.Cookies(req.URL) {
		cookies[cookie.Name] = cookie.Value
	}
	return cookies
}

func (c *Client) restoreCookies(cookies map[string]string) {
	req, err := http.NewRequest(http.MethodGet, c.router+"/", nil)
	if err != nil || c.http.Jar == nil || len(cookies) == 0 {
		return
	}
	values := make([]*http.Cookie, 0, len(cookies))
	for name, value := range cookies {
		values = append(values, &http.Cookie{Name: name, Value: value, Path: "/"})
	}
	c.http.Jar.SetCookies(req.URL, values)
}

// nonInteractive is set when running inside the GUI: never prompt on a
// terminal; ask the app for the password instead.
var nonInteractive bool

func promptPassword(router string) (string, error) {
	if nonInteractive {
		return "", core.ErrNeedLogin
	}
	if !term.IsTerminal(int(os.Stdin.Fd())) {
		return "", errors.New("no terminal available; set MC7510CTL_PASSWORD or add \"password\" to the config file")
	}
	fmt.Fprintf(os.Stderr, "Password for %s: ", router)
	b, err := term.ReadPassword(int(os.Stdin.Fd()))
	fmt.Fprintln(os.Stderr)
	return string(b), err
}

// resolvePassword returns a password from, in order: the environment
// variable named by cfg.PasswordEnv, the config file's stored Password, or
// (only if neither is set) an interactive terminal prompt.
func resolvePassword(cfg Config) (string, error) {
	if password := os.Getenv(cfg.PasswordEnv); password != "" {
		return password, nil
	}
	if cfg.Password != "" {
		return cfg.Password, nil
	}
	return promptPassword(cfg.Router)
}

func authenticate(c *Client, cfg Config, fresh bool) error {
	if rpcLocal != nil {
		// Local ubus as root needs no web-UI login (ubus_local.go).
		return nil
	}
	if !fresh {
		if token := os.Getenv(cfg.SessionEnv); token != "" {
			c.token = token
			c.cachedSession = true
			if err := c.establishEncryption(); err == nil {
				return nil
			}
			c.token = zeroSession
			c.cachedSession = false
		}
		if session, err := loadSession(sessionCachePath(cfg), cfg.Router); err == nil {
			c.token = session.Token
			c.restoreCookies(session.Cookies)
			// The browser repeats its RSA transport registration when restoring
			// the token kept in sessionStorage. Do the same before attempting a
			// protected modem RPC in a new CLI process.
			c.cachedSession = true
			if err := c.establishEncryption(); err == nil {
				return nil
			}
			c.token = zeroSession
			c.cachedSession = false
		}
	}
	c.cachedSession = false
	password, err := resolvePassword(cfg)
	if err != nil {
		return err
	}
	token, err := c.login(password)
	if err != nil {
		c.token = zeroSession
		return err
	}
	return saveSession(sessionCachePath(cfg), Session{Router: cfg.Router, Token: token, SavedAt: time.Now().Unix(), Cookies: c.sessionCookies()})
}

// loginAndSavePassword forces a fresh interactive password prompt (bypassing
// any cached session, environment variable, or already-stored password),
// logs in with it to confirm it's correct, then persists it to the config
// file so future runs never need to prompt again.
func loginAndSavePassword(c *Client, cfg Config, configPath string) error {
	password, err := promptPassword(cfg.Router)
	if err != nil {
		return err
	}
	token, err := c.login(password)
	if err != nil {
		return err
	}
	if err := saveSession(sessionCachePath(cfg), Session{Router: cfg.Router, Token: token, SavedAt: time.Now().Unix(), Cookies: c.sessionCookies()}); err != nil {
		fmt.Fprintf(os.Stderr, "warning: login succeeded but caching the session failed: %v\n", err)
	}
	savedPath, err := saveConfigPassword(configPath, password)
	if err != nil {
		return fmt.Errorf("login succeeded, but saving the password failed: %w", err)
	}
	fmt.Println("authenticated session cached")
	fmt.Println("Password saved to", savedPath)
	fmt.Fprintln(os.Stderr, "This file stores your router password in cleartext, readable only by you (mode 0600). Anyone who can read it can fully control this ODU.")
	return nil
}

func accessDenied(err error) bool {
	if err == nil {
		return false
	}
	message := strings.ToLower(err.Error())
	return strings.Contains(message, "access denied") || strings.Contains(message, "-32002")
}

func callProtected(c *Client, cfg Config, g Globals, spec callSpec, timeout time.Duration) (map[string]any, error) {
	return withAuthRetry(c, cfg, g, func() (map[string]any, error) {
		if timeout > 0 {
			return c.callWithTimeout(timeout, spec.Object, spec.Method, spec.Args)
		}
		return c.call(spec.Object, spec.Method, spec.Args)
	})
}

// Cached admin sessions need not retain Developer Options authorization. Check
// it before antenna operations, using the existing admin password if needed.
func callDeveloperProtected(c *Client, cfg Config, g Globals, spec callSpec) (map[string]any, error) {
	return withAuthRetry(c, cfg, g, func() (map[string]any, error) {
		info, err := c.call("zwrt_web", "web_info", nil)
		if err != nil {
			return nil, err
		}
		if value(info, "developer_option_loginfo") != "1" {
			password, err := resolvePassword(cfg)
			if err != nil {
				return nil, err
			}
			if err := c.developerLogin(password); err != nil {
				return nil, fmt.Errorf("developer-option login: %w", err)
			}
		}
		return c.call(spec.Object, spec.Method, spec.Args)
	})
}
