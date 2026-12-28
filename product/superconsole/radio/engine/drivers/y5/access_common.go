package y5

// Access capability probing shared by both builds. The SSH-bootstrap machinery
// that used to live here (key generation, LuCI restore, Dropbear/SFTP payload
// embedding) is operator tooling and lives in access.go (build tag operatortool); the
// on-device build neither needs nor ships it.

import (
	"fmt"
	"net"
	"net/url"
	"strings"
	"time"
)

type accessCaps struct {
	SSH       bool   `json:"ssh"`
	SFTP      bool   `json:"sftp"`
	Host      string `json:"host"`
	Identity  string `json:"identity,omitempty"`
	Error     string `json:"error,omitempty"`
	CheckedAt string `json:"checked_at"`
}

// accessController is the minimal view driver.go keeps of a running desktop
// bootstrap session. On-device it is always nil.
type accessController interface {
	stop()
	snapshot() map[string]any
}

func probeAccess(cfg Config) accessCaps {
	caps := accessCaps{Host: cfg.SSHHost, Identity: cfg.SSHIdentity, CheckedAt: time.Now().Format("15:04:05")}
	out, err := sshExec(cfg, `echo y5ctl-ok; [ -x /usr/libexec/sftp-server ] && echo y5ctl-sftp; true`, nil, 12*time.Second, true)
	if err != nil {
		caps.Error = err.Error()
		return caps
	}
	caps.SSH = strings.Contains(string(out), "y5ctl-ok")
	caps.SFTP = strings.Contains(string(out), "y5ctl-sftp")
	return caps
}

// routerIP returns the modem's LAN address from the router URL.
func routerIP(cfg Config) string {
	u, err := url.Parse(cfg.Router)
	if err != nil || u.Hostname() == "" {
		return "192.168.0.1"
	}
	return u.Hostname()
}

// lanIPFor finds this computer's IPv4 address on the modem's /24.
func lanIPFor(modem string) (string, error) {
	mip := net.ParseIP(modem).To4()
	if mip == nil {
		return "", fmt.Errorf("router address %q is not IPv4", modem)
	}
	ifaces, _ := net.Interfaces()
	for _, ifc := range ifaces {
		if ifc.Flags&net.FlagUp == 0 || ifc.Flags&net.FlagLoopback != 0 {
			continue
		}
		addrs, _ := ifc.Addrs()
		for _, a := range addrs {
			ipn, ok := a.(*net.IPNet)
			if !ok || ipn.IP.To4() == nil {
				continue
			}
			if ipn.Contains(mip) {
				return ipn.IP.String(), nil
			}
		}
	}
	return "", fmt.Errorf("this computer has no address on the modem's network (%s/24) — connect to the Y5 by Ethernet or its Wi-Fi", modem)
}

func isLocalIPv4(ip string) bool {
	want := net.ParseIP(ip).To4()
	if want == nil {
		return false
	}
	addrs, _ := net.InterfaceAddrs()
	for _, a := range addrs {
		if ipn, ok := a.(*net.IPNet); ok && ipn.IP.Equal(want) {
			return true
		}
	}
	return false
}
