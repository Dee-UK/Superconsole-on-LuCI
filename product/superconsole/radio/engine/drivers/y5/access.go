//go:build operatortool

package y5

// "Add modem access" (desktop only): the Dropbear (+ optional sftp-server)
// bootstrap delivered through a LuCI
// backup restore. The app generates a per-unit key, builds the restore
// tarball, serves the payloads on the LAN for the install window, proxies
// LuCI (hostname-gated) to localhost, then pins the host key and saves the
// SSH settings to the y5ctl config.

import (
	"archive/tar"
	"bytes"
	"compress/gzip"
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"embed"
	"encoding/json"
	"encoding/pem"
	"errors"
	"flag"
	"fmt"
	"net"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"sync"
	"text/template"
	"time"

	"golang.org/x/crypto/ssh"

	"modemctl/core"
)

//go:embed bootstrap
var bootstrapFS embed.FS

const luciVHost = "uhttp.greenpacketdevice.com"

// accessCaps, probeAccess, routerIP, lanIPFor and isLocalIPv4 are shared with
// the on-device build and live in access_common.go.

// ---------------------------------------------------------------- bootstrap session

type accessSession struct {
	mu        sync.Mutex
	Unit      string   `json:"unit"`
	WithSFTP  bool     `json:"with_sftp"`
	LanIP     string   `json:"lan_ip"`
	Modem     string   `json:"modem"`
	Base      string   `json:"base"`
	KeyPath   string   `json:"key_path"`
	KnownHost string   `json:"known_hosts"`
	KeyFP     string   `json:"key_fingerprint"`
	Tarball   string   `json:"tarball"`
	LuciURL   string   `json:"luci_url"`
	Events    []string `json:"events"`
	Fetched   []string `json:"fetched"`
	Reported  string   `json:"reported"`
	Stage     string   `json:"stage"` // waiting-restore, fetching, ssh-wait, verified, failed, cancelled
	HostKeyFP string   `json:"host_key_fingerprint,omitempty"`
	Verified  bool     `json:"verified"`
	Error     string   `json:"error,omitempty"`

	token    string
	cfgPath  string
	pubLine  string
	payload  *http.Server
	luci     *http.Server
	stopOnce sync.Once
}

func (a *accessSession) event(format string, args ...any) {
	a.mu.Lock()
	defer a.mu.Unlock()
	a.Events = append(a.Events, time.Now().Format("15:04:05")+"  "+fmt.Sprintf(format, args...))
}

func (a *accessSession) snapshot() map[string]any {
	a.mu.Lock()
	defer a.mu.Unlock()
	b, _ := json.Marshal(a)
	var m map[string]any
	_ = json.Unmarshal(b, &m)
	return m
}

func (a *accessSession) stop() {
	a.stopOnce.Do(func() {
		if a.payload != nil {
			_ = a.payload.Close()
		}
		if a.luci != nil {
			_ = a.luci.Close()
		}
	})
}

var reUnitName = regexp.MustCompile(`[^a-z0-9_-]+`)

// newKeypair writes a fresh ed25519 key (OpenSSH format) and returns the
// authorized_keys line and its fingerprint. Existing files are never replaced.
func newKeypair(path, comment string) (string, string, error) {
	if _, err := os.Stat(path); err == nil {
		return "", "", fmt.Errorf("%s already exists; choose another unit name", path)
	}
	pub, priv, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		return "", "", err
	}
	block, err := ssh.MarshalPrivateKey(priv, comment)
	if err != nil {
		return "", "", err
	}
	spub, err := ssh.NewPublicKey(pub)
	if err != nil {
		return "", "", err
	}
	line := strings.TrimSpace(string(ssh.MarshalAuthorizedKey(spub))) + " " + comment
	if err := os.MkdirAll(filepath.Dir(path), 0o700); err != nil {
		return "", "", err
	}
	if err := core.WriteNew(path, pem.EncodeToMemory(block), false); err != nil {
		return "", "", err
	}
	_ = os.Chmod(path, 0o600)
	if err := os.WriteFile(path+".pub", []byte(line+"\n"), 0o644); err != nil {
		return "", "", err
	}
	return line, ssh.FingerprintSHA256(spub), nil
}

func renderBootstrap(base, listenIP string, withSFTP bool) ([]byte, error) {
	src, err := bootstrapFS.ReadFile("bootstrap/rc.local.tmpl")
	if err != nil {
		return nil, err
	}
	t, err := template.New("rc").Parse(string(src))
	if err != nil {
		return nil, err
	}
	sftp := 0
	if withSFTP {
		sftp = 1
	}
	listen := listenIP + ":22"
	var buf bytes.Buffer
	err = t.Execute(&buf, map[string]any{"Base": base, "WithSFTP": sftp, "Listen": listen,
		"ListenRe": strings.ReplaceAll(listen, ".", `\.`)})
	return buf.Bytes(), err
}

func renderInit(listenIP string) []byte {
	b, _ := bootstrapFS.ReadFile("bootstrap/y5-ssh.init")
	return bytes.ReplaceAll(b, []byte("192.168.0.1:22"), []byte(listenIP+":22"))
}

// restoreTarball builds the startup script archive (also used by script tests).
func restoreTarball(rcLocal []byte) ([]byte, error) { return restoreTarballWithPayloads(rcLocal, nil) }

// Bundle public install payloads so boot does not depend on downloading from
// the computer. Private client keys are never included.
func restoreTarballWithPayloads(rcLocal []byte, files map[string][]byte) ([]byte, error) {
	var buf bytes.Buffer
	gz := gzip.NewWriter(&buf)
	tw := tar.NewWriter(gz)
	now := time.Now()
	if err := tw.WriteHeader(&tar.Header{Name: "etc/", Typeflag: tar.TypeDir, Mode: 0o755, ModTime: now, Format: tar.FormatUSTAR}); err != nil {
		return nil, err
	}
	if err := tw.WriteHeader(&tar.Header{Name: "etc/rc.local", Typeflag: tar.TypeReg, Mode: 0o755, Size: int64(len(rcLocal)), ModTime: now, Format: tar.FormatUSTAR}); err != nil {
		return nil, err
	}
	if _, err := tw.Write(rcLocal); err != nil {
		return nil, err
	}
	if len(files) > 0 {
		if err := tw.WriteHeader(&tar.Header{Name: "etc/y5ctl-bootstrap/", Typeflag: tar.TypeDir, Mode: 0700, ModTime: now, Format: tar.FormatUSTAR}); err != nil {
			return nil, err
		}
		names := make([]string, 0, len(files))
		for name := range files {
			names = append(names, name)
		}
		sort.Strings(names)
		for _, name := range names {
			switch name {
			case "dropbear", "dropbearkey", "y5-ssh.init", "authorized_keys", "sftp-server":
			default:
				return nil, fmt.Errorf("unexpected install payload %q", name)
			}
			data := files[name]
			if err := tw.WriteHeader(&tar.Header{Name: "etc/y5ctl-bootstrap/" + name, Typeflag: tar.TypeReg, Mode: 0600, Size: int64(len(data)), ModTime: now, Format: tar.FormatUSTAR}); err != nil {
				return nil, err
			}
			if _, err := tw.Write(data); err != nil {
				return nil, err
			}
		}
	}
	if err := tw.Close(); err != nil {
		return nil, err
	}
	if err := gz.Close(); err != nil {
		return nil, err
	}
	return buf.Bytes(), nil
}

func startAccessSession(cfg Config, cfgPath, unit, lanOverride string, withSFTP bool) (*accessSession, error) {
	unit = reUnitName.ReplaceAllString(strings.ToLower(strings.TrimSpace(unit)), "-")
	if unit == "" {
		unit = "y5-" + time.Now().Format("20060102")
	}
	modem := routerIP(cfg)
	lan, err := lanIPFor(modem)
	if lanOverride = strings.TrimSpace(lanOverride); lanOverride != "" {
		if !isLocalIPv4(lanOverride) {
			return nil, fmt.Errorf("%s is not an IPv4 address of this computer", lanOverride)
		}
		lan, err = lanOverride, nil
	}
	if err != nil {
		return nil, err
	}
	home, err := os.UserHomeDir()
	if err != nil {
		return nil, err
	}
	a := &accessSession{cfgPath: cfgPath, Unit: unit, WithSFTP: withSFTP, LanIP: lan, Modem: modem, token: core.RandomHex(12),
		KeyPath:   filepath.Join(home, ".ssh", "y5ctl_"+unit+"_ed25519"),
		KnownHost: filepath.Join(home, ".ssh", "y5ctl_"+unit+"_known_hosts"),
		Events:    []string{}, Fetched: []string{}, Stage: "waiting-restore"}
	a.pubLine, a.KeyFP, err = newKeypair(a.KeyPath, "y5ctl-"+unit)
	if err != nil {
		return nil, err
	}
	a.event("Created key %s (%s)", a.KeyPath, a.KeyFP)

	// Payload server on the LAN address, random port, random path prefix.
	ln, err := net.Listen("tcp", lan+":0")
	if err != nil {
		return nil, fmt.Errorf("cannot listen on %s: %w", lan, err)
	}
	a.Base = fmt.Sprintf("http://%s/%s", ln.Addr().String(), a.token)
	files := map[string][]byte{"y5-ssh.init": renderInit(modem), "authorized_keys": []byte(a.pubLine + "\n")}
	for _, n := range []string{"dropbear", "dropbearkey", "sftp-server"} {
		if n == "sftp-server" && !withSFTP {
			continue
		}
		b, _ := bootstrapFS.ReadFile("bootstrap/" + n)
		files[n] = b
	}
	mux := http.NewServeMux()
	mux.HandleFunc("/"+a.token+"/", func(w http.ResponseWriter, r *http.Request) {
		name := strings.TrimPrefix(r.URL.Path, "/"+a.token+"/")
		if name == "report" {
			s := r.URL.Query().Get("s")
			a.mu.Lock()
			a.Reported = s
			if a.Stage != "verified" && a.Stage != "cancelled" {
				if s == "start" {
					a.Stage = "fetching"
				}
				if s == "ok" {
					a.Stage = "ssh-wait"
				}
			}
			a.mu.Unlock()
			a.event("Modem reported: %s", map[string]string{"start": "bootstrap started", "ok": "bootstrap finished OK",
				"fail": "bootstrap FAILED (it will retry on the next reboot)", "sftp-skipped-space": "SFTP skipped, not enough flash space",
				"sftp-failed": "SFTP download failed (SSH unaffected)"}[s]+" ["+s+"]")
			w.WriteHeader(http.StatusNoContent)
			return
		}
		b, ok := files[name]
		if !ok {
			http.NotFound(w, r)
			return
		}
		a.mu.Lock()
		a.Fetched = append(a.Fetched, name)
		if a.Stage == "waiting-restore" {
			a.Stage = "fetching"
		}
		a.mu.Unlock()
		a.event("Modem downloaded %s (%d bytes)", name, len(b))
		w.Header().Set("Content-Type", "application/octet-stream")
		_, _ = w.Write(b)
	})
	a.payload = &http.Server{Handler: mux, ReadHeaderTimeout: 10 * time.Second}
	go func() { _ = a.payload.Serve(ln) }()
	a.event("Serving install files at %s/ (this session only)", a.Base)

	rc, err := renderBootstrap(a.Base, modem, withSFTP)
	if err != nil {
		a.stop()
		return nil, err
	}
	tgz, err := restoreTarballWithPayloads(rc, files)
	if err != nil {
		a.stop()
		return nil, err
	}
	dir := filepath.Join(dataDir(), "access", unit)
	if err := os.MkdirAll(dir, 0o755); err != nil {
		a.stop()
		return nil, err
	}
	a.Tarball = filepath.Join(dir, "y5-modem-access-restore.tar.gz")
	if err := os.WriteFile(a.Tarball, tgz, 0o644); err != nil {
		a.stop()
		return nil, err
	}
	_ = os.WriteFile(filepath.Join(dir, "rc.local"), rc, 0o644)
	a.event("Wrote restore file %s", a.Tarball)

	if err := a.startLuciProxy(modem); err != nil {
		a.event("LuCI proxy unavailable: %v", err)
	}
	go a.watch(cfg)
	return a, nil
}

// startLuciProxy exposes the modem's hostname-gated LuCI on localhost.
func (a *accessSession) startLuciProxy(modem string) error {
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		return err
	}
	local := ln.Addr().String()
	target := &url.URL{Scheme: "http", Host: modem}
	rp := &httputil.ReverseProxy{
		Rewrite: func(r *httputil.ProxyRequest) {
			r.SetURL(target)
			r.Out.Host = luciVHost
			for _, h := range []string{"Origin", "Referer"} {
				if v := r.In.Header.Get(h); v != "" {
					r.Out.Header.Set(h, strings.Replace(v, "http://"+local, "http://"+luciVHost, 1))
				}
			}
		},
		ModifyResponse: func(resp *http.Response) error {
			if loc := resp.Header.Get("Location"); loc != "" {
				resp.Header.Set("Location", strings.Replace(loc, "http://"+luciVHost, "http://"+local, 1))
			}
			return nil
		},
	}
	a.luci = &http.Server{ReadHeaderTimeout: 10 * time.Second, Handler: http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Host != local {
			http.Error(w, "forbidden", http.StatusForbidden)
			return
		}
		rp.ServeHTTP(w, r)
	})}
	go func() { _ = a.luci.Serve(ln) }()
	a.LuciURL = "http://" + local + "/cgi-bin/luci/admin/system/flash"
	return nil
}

// watch waits for the modem's SSH port after the restore, then pins the host
// key and verifies root access with the new key.
func (a *accessSession) watch(cfg Config) {
	deadline := time.Now().Add(45 * time.Minute)
	sawDown := false
	for time.Now().Before(deadline) {
		a.mu.Lock()
		stage, reported, fetched := a.Stage, a.Reported, len(a.Fetched)
		a.mu.Unlock()
		if stage == "cancelled" || stage == "verified" {
			return
		}
		if reported == "" && fetched == 0 {
			// Before the restore: note when the modem goes down for its reboot.
			if c, err := net.DialTimeout("tcp", a.Modem+":80", 2*time.Second); err != nil {
				if !sawDown {
					sawDown = true
					a.event("Modem went offline (rebooting after the restore?)")
				}
			} else {
				c.Close()
			}
		}
		c, err := net.DialTimeout("tcp", a.Modem+":22", 2*time.Second)
		if err != nil {
			time.Sleep(3 * time.Second)
			continue
		}
		c.Close()
		a.mu.Lock()
		a.Stage = "ssh-wait"
		a.mu.Unlock()
		a.event("SSH port is open; pinning host key and checking root access…")
		if err := a.verify(cfg); err != nil {
			a.event("Check failed: %v (will retry)", err)
			time.Sleep(5 * time.Second)
			continue
		}
		return
	}
	a.mu.Lock()
	if a.Stage != "verified" && a.Stage != "cancelled" {
		a.Stage, a.Error = "failed", "timed out waiting for the modem"
	}
	a.mu.Unlock()
}

func (a *accessSession) verify(cfg Config) error {
	c := cfg
	c.SSHHost, c.SSHIdentity, c.SSHKnownHosts = "root@"+a.Modem, a.KeyPath, a.KnownHost
	// First contact: trust-on-first-use into the unit's own known_hosts file.
	args := append([]string{"-o", "StrictHostKeyChecking=accept-new"}, sshArgs(c, `id -u; [ -f /etc/dropbear-y5/.bootstrap-done ] && echo marker; [ -x /usr/libexec/sftp-server ] && echo sftp; head -1 /etc/rc.local`, 8)...)
	out, err := runSSHArgs(args, 20*time.Second)
	if err != nil {
		return err
	}
	lines := strings.Fields(out)
	if len(lines) == 0 || lines[0] != "0" {
		return errors.New("connected, but not as root")
	}
	if !strings.Contains(out, "marker") {
		return errors.New("bootstrap marker missing")
	}
	fp := ""
	if kh, err := os.ReadFile(a.KnownHost); err == nil {
		for _, line := range strings.Split(string(kh), "\n") {
			if _, _, pk, _, _, err := ssh.ParseKnownHosts([]byte(line)); err == nil {
				fp = ssh.FingerprintSHA256(pk)
				break
			}
		}
	}
	path, err := saveConfigSSH(a.cfgPath, c.SSHHost, a.KeyPath, a.KnownHost)
	if err != nil {
		return fmt.Errorf("verified, but saving the config failed: %w", err)
	}
	a.mu.Lock()
	a.Stage, a.Verified, a.HostKeyFP = "verified", true, fp
	a.mu.Unlock()
	a.event("Root access verified (host key %s)%s", fp, map[bool]string{true: "; SFTP available", false: ""}[strings.Contains(out, "sftp")])
	a.event("Saved SSH settings to %s", path)
	a.stop()
	a.event("Stopped serving install files")
	return nil
}

func runSSHArgs(args []string, timeout time.Duration) (string, error) {
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	cmd := exec.CommandContext(ctx, "ssh", args...)
	hideConsole(cmd)
	var stdout, stderr bytes.Buffer
	cmd.Stdout, cmd.Stderr = &stdout, &stderr
	if err := cmd.Run(); err != nil {
		return "", fmt.Errorf("ssh: %s", strings.TrimSpace(stderr.String()+" "+err.Error()))
	}
	return stdout.String(), nil
}

// saveConfigSSH records the SSH host/key/known_hosts in the y5ctl config file.
func saveConfigSSH(path, host, identity, knownHosts string) (string, error) {
	if path == "" {
		path = defaultConfigPath()
	}
	if path == "" {
		return "", errors.New("cannot determine home directory")
	}
	fileCfg, err := loadConfigFileOrEmpty(path)
	if err != nil {
		return "", err
	}
	fileCfg.SSHHost, fileCfg.SSHIdentity, fileCfg.SSHKnownHosts = host, identity, knownHosts
	if err := os.MkdirAll(filepath.Dir(path), 0o700); err != nil {
		return "", err
	}
	b, err := json.MarshalIndent(fileCfg, "", "  ")
	if err != nil {
		return "", err
	}
	return path, os.WriteFile(path, b, 0o600)
}

// installSFTP uploads the embedded sftp-server to a unit that already has SSH.
func installSFTP(cfg Config) error {
	b, err := bootstrapFS.ReadFile("bootstrap/sftp-server")
	if err != nil {
		return err
	}
	out, err := sshExec(cfg, `df -k /overlay | awk 'NR==2 {print $4}'`, nil, 15*time.Second, true)
	if err != nil {
		return err
	}
	var free int
	if _, err := fmt.Sscan(strings.TrimSpace(string(out)), &free); err == nil && free < 700 {
		return fmt.Errorf("only %d KB free on the modem's flash; sftp-server needs about 450 KB plus headroom", free)
	}
	if _, err := sshExec(cfg, "mkdir -p /usr/libexec && cat > /usr/libexec/sftp-server.new && chmod 755 /usr/libexec/sftp-server.new && mv /usr/libexec/sftp-server.new /usr/libexec/sftp-server",
		b, 60*time.Second, true); err != nil {
		return err
	}
	got, err := devRead(cfg, "/usr/libexec/sftp-server")
	if err != nil || !bytes.Equal(got, b) {
		return errors.New("uploaded sftp-server does not match")
	}
	return nil
}

func runAccess(cfg Config, cfgPath string, args []string) {
	sub := "status"
	if len(args) > 1 {
		sub = args[1]
	}
	switch sub {
	case "status":
		printJSON(probeAccess(cfg))
	case "add-sftp":
		if err := installSFTP(cfg); err != nil {
			fail("access add-sftp: %v", err)
		}
		fmt.Println("Installed /usr/libexec/sftp-server (OpenSSH 10.5p1); Dropbear serves SFTP from it.")
	case "setup":
		fs := flag.NewFlagSet("access setup", flag.ContinueOnError)
		unit := fs.String("unit", "", "unit name used for the key file names")
		withSFTP := fs.Bool("sftp", false, "also install sftp-server")
		lanIP := fs.String("lan-ip", "", "this computer's address as seen by the modem (default: auto)")
		if err := fs.Parse(args[2:]); err != nil {
			fail("access setup: %v", err)
		}
		a, err := startAccessSession(cfg, cfgPath, *unit, *lanIP, *withSFTP)
		if err != nil {
			fail("access setup: %v", err)
		}
		fmt.Printf(`Modem access setup is ready.

  1. Open LuCI:  %s
     Log in as root (default password on tested firmware: gp@turin).
  2. Under "Restore", upload:  %s
     and confirm. The modem restores the file and reboots.
  3. Leave this running. After the reboot the modem downloads Dropbear from
     this computer and y5ctl verifies root access with the new key.

Press Ctrl-C to cancel.

`, a.LuciURL, a.Tarball)
		seen := 0
		for {
			snap := a.snapshot()
			events, _ := snap["events"].([]any)
			for ; seen < len(events); seen++ {
				fmt.Println(events[seen])
			}
			switch snap["stage"] {
			case "verified":
				fmt.Println("\nDone. SSH features are now enabled for y5ctl.")
				return
			case "failed":
				a.stop()
				fail("access setup failed: %v", snap["error"])
			}
			time.Sleep(time.Second)
		}
	default:
		fail("access requires status|setup|add-sftp")
	}
}
