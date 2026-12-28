//go:build operatortool

package mc7510

// USB bootstrap uses a locally attached, explicitly identified modem. Host trust
// is established through that USB channel, never by accepting a network scan.
import (
	"context"
	"crypto/rand"
	"crypto/rsa"
	"crypto/sha256"
	"crypto/x509"
	"embed"
	"encoding/pem"
	"errors"
	"fmt"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"time"

	"golang.org/x/crypto/ssh"
	"modemctl/core"
)

//go:embed bootstrap
var mcBootstrap embed.FS

type usbSetup struct {
	mu          sync.Mutex
	Stage       string `json:"stage"`
	Message     string `json:"message"`
	Serial      string `json:"serial"`
	Fingerprint string `json:"fingerprint"`
	Directory   string `json:"directory"`
	BootID      string `json:"-"`
	withSFTP    bool
	busy        bool
}

func (u *usbSetup) update(stage, message string) {
	u.mu.Lock()
	defer u.mu.Unlock()
	u.Stage = stage
	u.Message = message
}
func (u *usbSetup) snapshot() map[string]any {
	u.mu.Lock()
	defer u.mu.Unlock()
	return map[string]any{"stage": u.Stage, "message": u.Message, "serial": u.Serial, "fingerprint": u.Fingerprint, "directory": u.Directory, "busy": u.busy}
}
func adbProgram() (string, error) {
	if p, err := exec.LookPath("adb"); err == nil {
		return p, nil
	}
	exe, _ := os.Executable()
	for _, p := range []string{"/opt/homebrew/bin/adb", "/usr/local/bin/adb", filepath.Join(filepath.Dir(exe), "platform-tools", "adb.exe"), filepath.Join(filepath.Dir(exe), "platform-tools", "adb")} {
		if st, e := os.Stat(p); e == nil && !st.IsDir() {
			return p, nil
		}
	}
	return "", errors.New("ADB not found. Install Android SDK Platform-Tools and add adb to PATH (on Windows it may also be in platform-tools beside the app), then retry")
}
func adbRun(serial string, args ...string) (string, error) {
	p, err := adbProgram()
	if err != nil {
		return "", err
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	if serial != "" {
		args = append([]string{"-s", serial}, args...)
	}
	cmd := exec.CommandContext(ctx, p, args...)
	hideConsole(cmd)
	b, err := cmd.CombinedOutput()
	if err != nil {
		return "", fmt.Errorf("ADB: %w: %s", err, strings.TrimSpace(string(b)))
	}
	return strings.TrimSpace(string(b)), nil
}

// isMC7510USB reports whether the USB descriptors advertise the MC7510. The
// modem is a MediaTek mt7990 (board evb6990_cpe_mt7990_emmc); the Y5-210's
// mt6890 is deliberately excluded so a connected Y5 is never picked up here.
func isMC7510USB(fields []string) bool {
	for _, f := range fields {
		switch {
		case f == "model:MC7510", f == "product:mt7990", f == "product:mt6990":
			return true
		case strings.HasPrefix(f, "product:") && (strings.Contains(f, "MC7510") || strings.Contains(f, "mt7990") || strings.Contains(f, "6990")):
			return true
		}
	}
	return false
}

// hasUSBDescriptor reports whether adb advertised any product/model/device
// string for this entry. In the modem's root-ADB debug mode (Z-Mode 0) it
// advertises none, so a bare entry is how the MC7510 normally appears.
func hasUSBDescriptor(fields []string) bool {
	for _, f := range fields {
		if strings.HasPrefix(f, "product:") || strings.HasPrefix(f, "model:") || strings.HasPrefix(f, "device:") {
			return true
		}
	}
	return false
}

// selectUSBDevice picks the MC7510 among attached ADB devices. It prefers an
// entry that explicitly identifies as the MC7510; otherwise it falls back to a
// lone descriptor-less entry, since the modem advertises nothing in debug mode.
// usbProbe then confirms the true identity over the shell (root, aarch64, and
// the profile's LAN address), so a stray descriptor-less device cannot pass.
// errNoUSBDevice means no candidate device was listed yet (as opposed to too
// many). usbProbe retries on it, since the adb daemon may still be enumerating.
var errNoUSBDevice = errors.New("no MC7510 service USB device is ready. Enable debug mode, connect the service USB cable, and authorise the ADB connection, then retry")

func selectUSBDevice(raw string) (string, error) {
	var identified, bare, unauthorized []string
	for _, line := range strings.Split(raw, "\n") {
		f := strings.Fields(line)
		if len(f) < 2 {
			continue
		}
		if f[1] == "unauthorized" {
			unauthorized = append(unauthorized, f[0])
			continue
		}
		if f[1] != "device" {
			continue
		}
		switch {
		case isMC7510USB(f):
			identified = append(identified, f[0])
		case !hasUSBDescriptor(f):
			bare = append(bare, f[0])
		}
	}
	if len(identified) == 1 {
		return identified[0], nil
	}
	if len(identified) == 0 && len(bare) == 1 {
		return bare[0], nil
	}
	if n := len(identified) + len(bare); n > 0 {
		return "", fmt.Errorf("connect only the MC7510 service USB device; found %d candidate devices", n)
	}
	if len(unauthorized) > 0 {
		return "", errors.New("the USB device is connected but not authorised for ADB. Approve the debugging prompt, or re-run “Enable USB debug”, then retry")
	}
	return "", errNoUSBDevice
}
func usbProbe(cfg Config) (string, error) {
	// A Finder-launched app does not inherit the shell's running adb server, so
	// the first query can land before USB enumeration finishes. Start the
	// server explicitly and give the device a few seconds to appear.
	_, _ = adbRun("", "start-server")
	var raw string
	var err error
	serial := ""
	deadline := time.Now().Add(6 * time.Second)
	for {
		raw, err = adbRun("", "devices", "-l")
		if err != nil {
			return "", err
		}
		serial, err = selectUSBDevice(raw)
		if err == nil || err != errNoUSBDevice || time.Now().After(deadline) {
			break
		}
		time.Sleep(500 * time.Millisecond)
	}
	if err != nil {
		if err == errNoUSBDevice {
			// Surface what adb actually reported; empty output usually means the
			// app cannot reach adb or no device is attached in its context.
			if listing := strings.TrimSpace(raw); listing != "" && listing != "List of devices attached" {
				return "", fmt.Errorf("%w\nadb reported:\n%s", err, listing)
			}
		}
		return "", err
	}
	ip := net.ParseIP(hostOf(cfg.Router))
	if ip == nil || ip.To4() == nil {
		return "", errors.New("USB setup requires the modem's LAN IPv4 address")
	}
	raw, err = adbRun(serial, "shell", "id -u; uname -m; ip -4 -o addr show")
	if err != nil {
		return "", err
	}
	lines := strings.Split(raw, "\n")
	if len(lines) < 3 || strings.TrimSpace(lines[0]) != "0" || strings.TrimSpace(lines[1]) != "aarch64" || !strings.Contains(raw, " "+ip.String()+"/") {
		return "", errors.New("USB device must be root, aarch64, and have the same LAN address as this profile")
	}
	return serial, nil
}
func (d *driver) usbRoutes(api func(string, func(*http.Request) (any, error))) {
	api("/api/x/mc7510/setup", func(r *http.Request) (any, error) { return d.usb.snapshot(), nil })
	api("/api/x/mc7510/setup/start", d.apiUSBStart)
	api("/api/x/access/sftp", d.apiInstallSFTP)
	api("/api/x/mc7510/setup/reboot", d.apiUSBReboot)
}
func (d *driver) apiUSBStart(r *http.Request) (any, error) {
	var req struct {
		Action string `json:"action"`
		SFTP   bool   `json:"sftp"`
	}
	if err := core.DecodeBody(r, &req); err != nil {
		return nil, err
	}
	if req.Action != "debug" && req.Action != "install" {
		return nil, errors.New("choose debug or install")
	}
	if _, err := adbProgram(); err != nil {
		return nil, err
	}
	if req.Action == "debug" {
		if _, err := d.locked(func() (any, error) {
			return withAuthRetry(d.client, d.cfg, d.g, func() (bool, error) { return true, nil })
		}); err != nil {
			return nil, err
		}
	}
	d.usb.mu.Lock()
	if d.usb.busy || d.usb.Stage == "installed" || d.usb.Stage == "verified" {
		d.usb.mu.Unlock()
		return nil, errors.New("setup already running")
	}
	d.usb.busy = true
	d.usb.mu.Unlock()
	go func() {
		defer func() { d.usb.mu.Lock(); d.usb.busy = false; d.usb.mu.Unlock() }()
		var err error
		if req.Action == "debug" {
			d.usb.update("debug", "Enabling service USB debug mode…")
			_, err = d.locked(func() (any, error) {
				return callProtected(d.client, d.cfg, d.g, callSpec{Object: "zwrt_bsp.usb", Method: "set", Args: map[string]any{"mode": "debug"}}, 0)
			})
			if err == nil {
				d.usb.update("usb-ready", "Debug mode enabled. Connect the service USB cable, then choose Install.")
			}
		} else {
			err = d.installUSB(req.SFTP)
		}
		if err != nil {
			d.usb.update("failed", err.Error()+". Keep the USB cable connected. Your local setup keys are retained for recovery.")
		}
	}()
	return map[string]any{"ok": true}, nil
}
func mcInitScript(ip string) string {
	return "#!/bin/sh /etc/rc.common\nSTART=95\nSTOP=10\nUSE_PROCD=1\nstart_service() {\n procd_open_instance\n procd_set_param command /etc/dropbear/dropbear -F -E -s -g -j -k -r /etc/dropbear/mc7510_host_rsa -p " + ip + ":2222\n procd_set_param stderr 1\n procd_set_param respawn\n procd_close_instance\n}\n"
}
func (d *driver) installUSB(withSFTP bool) error {
	cfg := d.conf()
	d.usb.update("checking", "Checking the attached modem…")
	serial, err := usbProbe(cfg)
	if err != nil {
		return err
	}
	// Only fresh installs: never replace a working service or host identity.
	raw, err := adbRun(serial, "shell", "test ! -e /etc/init.d/mc7510-ssh && test ! -e /etc/dropbear/dropbear && test ! -e /etc/dropbear/mc7510_host_rsa && echo fresh")
	if err != nil || strings.TrimSpace(raw) != "fresh" {
		return errors.New("an SSH installation already exists; use the existing connection instead of reinstalling")
	}
	if withSFTP {
		raw, err = adbRun(serial, "shell", "test ! -e /usr/libexec/sftp-server && echo fresh")
		if err != nil || raw != "fresh" {
			return errors.New("SFTP already exists; uncheck Install SFTP")
		}
	}
	// Reserve space for staged and installed payloads plus filesystem overhead.
	for _, mount := range []string{"/tmp", "/etc"} {
		free, e := adbRun(serial, "shell", "df -Pk "+mount+" | tail -1")
		fields := strings.Fields(free)
		if e != nil || len(fields) < 4 {
			return errors.New("cannot verify free space on modem")
		}
		kb, e := strconv.ParseInt(fields[3], 10, 64)
		if e != nil || kb < 2048 {
			return errors.New("at least 2 MB free is required in modem temporary storage and overlay")
		}
	}
	base, err := os.UserConfigDir()
	if err != nil {
		return err
	}
	base = filepath.Join(base, "Modem Control", "mc7510-ssh")
	if err = os.MkdirAll(base, 0700); err != nil {
		return err
	}
	dir, err := os.MkdirTemp(base, "unit-")
	if err != nil {
		return err
	}
	boot, err := adbRun(serial, "shell", "cat /proc/sys/kernel/random/boot_id")
	if err != nil || boot == "" {
		return errors.New("cannot read device boot ID")
	}
	d.usb.mu.Lock()
	d.usb.Serial = serial
	d.usb.Directory = dir
	d.usb.BootID = boot
	d.usb.withSFTP = withSFTP
	d.usb.mu.Unlock()
	d.usb.update("keys", "Generating a new key for this modem…")
	key, err := rsa.GenerateKey(rand.Reader, 3072)
	if err != nil {
		return err
	}
	private := pem.EncodeToMemory(&pem.Block{Type: "RSA PRIVATE KEY", Bytes: x509.MarshalPKCS1PrivateKey(key)})
	pub, err := ssh.NewPublicKey(&key.PublicKey)
	if err != nil {
		return err
	}
	identity := filepath.Join(dir, "id_rsa")
	if err = os.WriteFile(identity, private, 0600); err != nil {
		return err
	}
	files := map[string][]byte{"authorized_keys": ssh.MarshalAuthorizedKey(pub), "mc7510-ssh.init": []byte(mcInitScript(hostOf(cfg.Router)))}
	names := []string{"dropbear"}
	if withSFTP {
		names = append(names, "sftp-server")
	}
	for _, name := range names {
		files[name], err = mcBootstrap.ReadFile("bootstrap/" + name)
		if err != nil {
			return err
		}
	}
	if fmt.Sprintf("%x", sha256.Sum256(files["dropbear"])) != "6dc9fe73441f7db4fcb8b64ff231a9e1eca20d620b246a9bca78999cc9be0585" {
		return errors.New("bundled Dropbear checksum mismatch")
	}
	remote := "/tmp/modemctl-" + filepath.Base(dir)
	if _, err = adbRun(serial, "shell", "umask 077; mkdir "+shellQuote(remote)); err != nil {
		return err
	}
	d.usb.update("uploading", "Uploading SSH files over USB…")
	for name, b := range files {
		local := filepath.Join(dir, name)
		if err = os.WriteFile(local, b, 0600); err != nil {
			return err
		}
		if _, err = adbRun(serial, "push", local, remote+"/"+name); err != nil {
			return err
		}
		sum, e := adbRun(serial, "shell", "sha256sum "+shellQuote(remote+"/"+name))
		if e != nil || !strings.HasPrefix(sum, fmt.Sprintf("%x ", sha256.Sum256(b))) {
			return fmt.Errorf("USB upload verification failed for %s", name)
		}
	}
	d.usb.update("installing", "Installing a LAN-only, key-only SSH service…")
	script := "set -e; umask 077; cd " + shellQuote(remote) + `; test -e /lib/ld-musl-aarch64.so.1
chmod 700 dropbear
ln -s dropbear dropbearkey
./dropbearkey -t rsa -s 2048 -f host_rsa >/dev/null
mkdir -p /etc/dropbear
chmod 700 /etc/dropbear
cp dropbear /etc/dropbear/dropbear
cp host_rsa /etc/dropbear/mc7510_host_rsa
printf '\n' >> /etc/dropbear/authorized_keys
cat authorized_keys >> /etc/dropbear/authorized_keys
chmod 600 /etc/dropbear/authorized_keys /etc/dropbear/mc7510_host_rsa
cp mc7510-ssh.init /etc/init.d/mc7510-ssh
chmod 755 /etc/init.d/mc7510-ssh
`
	// SFTP is installed separately, after SSH is verified: it is optional, and
	// its target (/usr/libexec, dropbear's compiled sftp-server path) is a
	// read-only squashfs mount on some firmware, so it must never abort the
	// mandatory SSH install.
	// Read the host key back FIRST: it is the one thing we cannot recover later,
	// and it does not depend on the service running. enable/start are then
	// best-effort — adb shell masks the remote exit code, so a transient
	// non-zero from procd must not abort the script before the key is printed.
	// The network verification below is the real proof the service is up.
	script += "./dropbearkey -y -f /etc/dropbear/mc7510_host_rsa\n"
	script += "/etc/init.d/mc7510-ssh enable || true\n"
	script += "/etc/init.d/mc7510-ssh start || true\n"
	raw, err = adbRun(serial, "shell", script)
	if err != nil {
		return err
	}
	var hostKey ssh.PublicKey
	for _, line := range strings.Split(raw, "\n") {
		if strings.HasPrefix(line, "ssh-rsa ") {
			hostKey, _, _, _, err = ssh.ParseAuthorizedKey([]byte(line))
			break
		}
	}
	if err != nil || hostKey == nil {
		return errors.New("cannot retrieve host key over USB; network trust has not been granted")
	}
	kh := filepath.Join(dir, "known_hosts")
	entry := "[" + hostOf(cfg.Router) + "]:2222 " + string(ssh.MarshalAuthorizedKey(hostKey))
	if err = os.WriteFile(kh, []byte(entry), 0600); err != nil {
		return err
	}
	cfg.SSHHost = "root@" + hostOf(cfg.Router)
	cfg.SSHIdentity = identity
	cfg.SSHKnownHosts = kh
	cfg.SSHPort = 2222
	cfg.SSHLegacyRSA = true
	// Save trust and credentials before network verification for recoverability.
	if err = d.saveUSBConfig(cfg); err != nil {
		return err
	}
	d.usb.mu.Lock()
	d.usb.Fingerprint = ssh.FingerprintSHA256(hostKey)
	d.usb.mu.Unlock()
	d.usb.update("verifying", "Host key pinned through USB. Checking SSH…")
	// procd starts dropbear asynchronously, so give the listener a moment to
	// bind before deciding the service is down.
	for attempt := 0; ; attempt++ {
		raw, err = sshExecString(cfg, "id -u; cat /proc/sys/kernel/random/boot_id")
		if err == nil || attempt >= 4 {
			break
		}
		time.Sleep(time.Second)
	}
	if err != nil {
		return err
	}
	if raw != "0\n"+boot {
		return errors.New("SSH identity/boot ID did not match the USB device")
	}
	// Optional SFTP: copy sftp-server to dropbear's compiled path and runtime
	// check it. On firmware where /usr/libexec is a read-only mount this cannot
	// succeed; report it, but never fail the SSH install over it.
	sftpNote := ""
	if withSFTP {
		if installSFTP(serial, remote) {
			d.mu.Lock()
			d.sftpAvailable = true
			d.mu.Unlock()
			sftpNote = " SFTP is enabled."
		} else {
			sftpNote = " SFTP setup failed; SSH still works. Check the SFTP installation before retrying."
		}
	}
	_, _ = adbRun(serial, "shell", "rm -rf "+shellQuote(remote))
	d.usb.update("installed", "SSH verified."+sftpNote+" Choose Reboot and verify to check that access survives a reboot; keep the USB cable connected.")
	return nil
}

// USB and SSH setup use the same persistent SFTP installation path.
func installSFTP(serial, remote string) bool {
	out, err := adbRun(serial, "shell", mcSFTPInstallScript(remote+"/sftp-server"))
	return err == nil && strings.Contains(out, "SFTP_OK")
}
func sshExecString(cfg Config, command string) (string, error) {
	b, e := sshExec(cfg, command, nil, 15*time.Second, true)
	return strings.TrimSpace(string(b)), e
}
func (d *driver) saveUSBConfig(cfg Config) error {
	d.mu.Lock()
	defer d.mu.Unlock()
	saved, err := loadConfigFileOrEmpty(d.cfgPath)
	if err != nil {
		return err
	}
	saved.SSHHost = cfg.SSHHost
	saved.SSHIdentity = cfg.SSHIdentity
	saved.SSHKnownHosts = cfg.SSHKnownHosts
	saved.SSHPort = cfg.SSHPort
	saved.SSHLegacyRSA = cfg.SSHLegacyRSA
	if err = os.MkdirAll(filepath.Dir(d.cfgPath), 0700); err != nil {
		return err
	}
	f, err := os.CreateTemp(filepath.Dir(d.cfgPath), ".usb-config-")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	if _, err = f.Write(mustJSON(saved)); err != nil {
		f.Close()
		return err
	}
	if err = f.Close(); err != nil {
		return err
	}
	if err = os.Rename(f.Name(), d.cfgPath); err != nil {
		return err
	}
	d.cfg = saved
	return nil
}
func (d *driver) apiUSBReboot(r *http.Request) (any, error) {
	if err := core.RequirePOST(r); err != nil {
		return nil, err
	}
	d.usb.mu.Lock()
	if d.usb.busy || d.usb.Stage != "installed" {
		d.usb.mu.Unlock()
		return nil, errors.New("complete installation before reboot verification")
	}
	d.usb.busy = true
	oldBoot := d.usb.BootID
	serial := d.usb.Serial
	d.usb.mu.Unlock()
	// Only re-check SFTP across the reboot if it was actually installed.
	d.mu.Lock()
	withSFTP := d.sftpAvailable
	d.mu.Unlock()
	go func() {
		defer func() { d.usb.mu.Lock(); d.usb.busy = false; d.usb.mu.Unlock() }()
		d.usb.update("rebooting", "Rebooting; checking that SSH returns with a new boot ID…")
		if _, err := adbRun(serial, "reboot"); err != nil {
			d.usb.update("failed", err.Error())
			return
		}
		cfg := d.conf()
		deadline := time.Now().Add(3 * time.Minute)
		for time.Now().Before(deadline) {
			time.Sleep(3 * time.Second)
			raw, err := sshExecString(cfg, "id -u; cat /proc/sys/kernel/random/boot_id")
			f := strings.Fields(raw)
			if err == nil && len(f) == 2 && f[0] == "0" && f[1] != oldBoot {
				if withSFTP {
					if _, e := sshExecString(cfg, "/usr/libexec/sftp-server -Q requests"); e != nil {
						d.usb.update("failed", "SSH survived reboot but SFTP verification failed; keep USB connected.")
						return
					}
				}
				d.usb.update("verified", "SSH survived reboot with the pinned host key. You can disconnect the USB cable.")
				return
			}
		}
		d.usb.update("failed", "SSH did not return with a new boot ID within three minutes. Keep USB connected; keys and pinned host identity remain saved.")
	}()
	return map[string]any{"ok": true}, nil
}

func (d *driver) apiInstallSFTP(r *http.Request) (any, error) {
	if err := core.RequirePOST(r); err != nil {
		return nil, err
	}
	return d.locked(func() (any, error) {
		cfg := d.cfg
		raw, err := sshExecString(cfg, "id -u; test ! -e /usr/libexec/sftp-server && echo fresh")
		if err != nil || raw != "0\nfresh" {
			return nil, errors.New("root SSH is required and an existing SFTP server will not be overwritten")
		}
		payload, err := mcBootstrap.ReadFile("bootstrap/sftp-server")
		if err != nil {
			return nil, err
		}
		token := make([]byte, 12)
		if _, err = rand.Read(token); err != nil {
			return nil, err
		}
		tmp := fmt.Sprintf("/tmp/modemctl-sftp-%x", token)
		defer sshExec(cfg, "rm -f "+shellQuote(tmp), nil, 10*time.Second, false)
		if _, err = sshExec(cfg, "umask 077; cat > "+shellQuote(tmp), payload, 30*time.Second, true); err != nil {
			return nil, err
		}
		sum, err := sshExecString(cfg, "sha256sum "+shellQuote(tmp))
		if err != nil || !strings.HasPrefix(sum, fmt.Sprintf("%x ", sha256.Sum256(payload))) {
			return nil, errors.New("SFTP upload checksum mismatch")
		}
		_, err = sshExecString(cfg, mcSFTPInstallScript(tmp))
		if err != nil {
			return nil, err
		}
		d.sftpChecked = true
		d.sftpAvailable = true
		d.sftpHost = cfg.SSHHost
		return map[string]any{"message": "SFTP installed with boot persistence and runtime checked"}, nil
	})
}
