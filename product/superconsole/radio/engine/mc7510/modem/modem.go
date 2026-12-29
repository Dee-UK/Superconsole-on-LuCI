// Package modem is the MC7510 adapter's only route to the hardware: ZTE's ubus
// through the /bin/ubus client, and the ATCI socket. There is one route for each and
// no fallback between them. In the 25.12 view the production bus is reached through
// a directory bind, so every call finds whichever socket exists now.
package modem

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"os"
	"os/exec"
	"regexp"
	"strconv"
	"strings"
	"syscall"
	"time"
)

const (
	nativeSocket     = "/var/run/ubus/ubus.sock"
	productionSocket = "/opt/sc-host/prod-ubus.sock"
	atciSocket       = "/dev/adb_atci_socket"
	ubusClient       = "/bin/ubus"
	ubusSeconds      = 5
	changeSeconds    = 30
	reselectSeconds  = 20
	atTimeout        = 8 * time.Second
	atResponseLimit  = 65536
	leasePath        = "/tmp/sc-radio-modem.lock"
)

// ubus statuses that say nothing about whether the call took effect: the client gave
// up waiting, or lost the bus.
const (
	ubusTimeout      = 7
	ubusNoConnection = 10
)

// ErrRejected marks a write the modem definitely did not act on. Any other write
// error leaves its effect unknown.
var ErrRejected = errors.New("rejected by the modem")

// Modem is what the adapter needs from the hardware.
type Modem interface {
	// Call makes one ubus read, with optional JSON arguments.
	Call(object, method string, args ...string) (map[string]any, error)
	// Read sends one AT command from the fixed read list.
	Read(command string) (string, error)
	// Query sends one raw AT command that ReadOnly accepts.
	Query(command string) (string, error)
}

// Writer is the modem's write route. Only mc7510/write holds it, and every change it
// makes goes through control.
type Writer interface {
	Modem
	// Change makes one call from the fixed list of ZTE setters.
	Change(object, method, args string) error
	// SetLTEBands sends one AT+EPBSE write.
	SetLTEBands(command string) error
	// Raw sends one raw AT command of any kind, for the Diagnostics slider.
	Raw(command string) (string, error)
	// Reselect asks the modem to run cell selection again.
	Reselect() error
}

// reads is the complete fixed AT read list, extended only deliberately: AT+EDMFAPP is
// an engineering dispatcher, so only documented selectors belong here.
var reads = map[string]bool{
	"AT+EDMFAPP=6,11,7":  true,
	"AT+EDMFAPP=6,11,11": true,
	"AT+EDMFAPP=6,23":    true,
	"AT+EDMFAPP=6,22":    true,
	"AT+EDMFAPP=6,14,7":  true,
	"AT+EDMFAPP=6,14,11": true,
	"AT+EDMFAPP=6,15,7":  true,
	"AT+EDMFAPP=6,15,11": true,
	"AT+EDMFAPP=6,16,7":  true,
	"AT+EDMFAPP=6,16,11": true,
	"AT+EDMFAPP=6,17":    true,
	"AT+EDMFAPP=6,18":    true,
	"AT+EDMFAPP=6,12":    true, "AT+EDMFAPP=6,4": true, "AT+EDMFAPP=6,9": true, "AT+EPBSE?": true, "AT+EPBSEH?": true,
	"AT+CGCONTRDP": true, "AT+CGDCONT?": true, "AT+EGREG?": true, "AT+ECASW?": true, "AT+ESBP?": true, "AT+ECACOMB=0,0": true, "ATI": true,
	`AT+ESBP=7,"SBP_CONFIG_CA_COMB_BY_SBPID"`: true,
	"AT+ECACOMB=0,2": true,
	`AT+ESBP=7,"SBP_CONFIG_ENDC_COMB_BY_SBPID"`:     true,
	`AT+ESBP=7,"SBP_ENDC_BC_CHECK_LTE_CA_REPORTED"`: true,
	`AT+ESBP=7,"SBP_NR_CA_WHITE_LIST_FALLBACK"`:     true}

// changes is the complete fixed list of radio setters and the native system restart. nwinfo_reset_band_cell_setting is
// deliberately absent, because it clears the band lists as well as the cell locks.
var changes = map[string]bool{"zte_nwinfo_api.nwinfo_set_netselect": true, "zte_nwinfo_api.nwinfo_set_nrbandlock": true,
	"zte_nwinfo_api.nwinfo_lock_lte_cell": true, "zte_nwinfo_api.nwinfo_lock_nr_cell": true, "zte_nwinfo_api.nwinfo_set_sa_celllock": true,
	"zte_nwinfo_api.nwinfo_set_odu_as_mode": true, "system.reboot": true,
	"zwrt_data.set_wwaniface": true, "zwrt_apn_object.add_manu_apn": true, "zwrt_apn_object.delete_manu_apn": true, "zwrt_apn_object.set_apn_mode": true, "zwrt_apn_object.enable_manu_apn_id": true}

var bandWrite = regexp.MustCompile(`^AT\+EPBSE=[0-9]+(,[0-9]+){9}$`)

// A single extended query or test form, not a chain ending in one.
var atQuery = regexp.MustCompile(`^AT[+^][A-Z][A-Z0-9_]*=?\?$`)

// ReadOnly says whether a raw command only reads, for the Diagnostics page.
func ReadOnly(command string) bool {
	c := strings.ToUpper(strings.TrimSpace(command))
	if Refused(c) != "" {
		return false
	}
	return reads[c] || c == "AT+CLAC" || atQuery.MatchString(c)
}

// Refused gives the reason a query form must still not be sent, or "". AT+COPS=?
// looks like a query but runs a network search for up to three minutes, which
// disturbs service and outlasts rpcd's call limit.
func Refused(command string) string {
	if strings.ToUpper(strings.TrimSpace(command)) == "AT+COPS=?" {
		return "AT+COPS=? runs a network search. Use Scan."
	}
	return ""
}

// Local reaches the modem from the view.
type Local struct {
	UbusSocket string
	ATCISocket string
	ATTimeout  time.Duration
	LeasePath  string
}

// New returns the production route.
func New() *Local {
	return &Local{UbusSocket: productionSocket, ATCISocket: atciSocket, ATTimeout: atTimeout, LeasePath: leasePath}
}

// Call runs one ubus read.
func (l *Local) Call(object, method string, args ...string) (map[string]any, error) {
	return l.ubus(ubusSeconds, radioReadObject(object, method), method, args...)
}

// Change makes one call from the fixed list. ZTE's setters answer late when they
// restart the radio, so it allows longer than a read. Firmware reports its own
// failures in a result field, which a successful ubus call can carry.
func (l *Local) Change(object, method, args string) error {
	if object == "system" && method == "reboot" && args != "{}" {
		return fmt.Errorf("%w: native reboot accepts only empty arguments", ErrRejected)
	}
	if !changes[object+"."+method] {
		return fmt.Errorf("%w: %s.%s is not on the write list", ErrRejected, object, method)
	}
	out, err := l.ubus(changeSeconds, object, method, args)
	if err != nil {
		return err
	}
	if code, ok := out["result"]; ok {
		if n, err := strconv.Atoi(strings.TrimSpace(fmt.Sprint(code))); err == nil && n != 0 {
			return fmt.Errorf("%w: %s.%s returned %d", ErrRejected, object, method, n)
		}
	}
	return nil
}

// Reselect is AT+COPS=0 through ZTE's bridge, the route proven to engage a stored cell
// list while NAS stays attached and the data bearer is kept.
func (l *Local) Reselect() error {
	_, err := l.ubus(reselectSeconds, "zwrt_zte_mdm.api", "run_at_process", `{"cmd":"AT+COPS=0"}`)
	return err
}

// SetLTEBands sends one band write, which must be complete and well formed.
func (l *Local) SetLTEBands(command string) error {
	if !bandWrite.MatchString(command) {
		return fmt.Errorf("%w: not a band write", ErrRejected)
	}
	_, err := l.exchange(command)
	return err
}

// Raw sends one command, of any kind, unless it is refused outright. The caller has
// the operator's explicit permission. One line only: a line ending would start a
// second command that nothing has checked.
func (l *Local) Raw(command string) (string, error) {
	command = strings.TrimSpace(command)
	if why := Refused(command); why != "" {
		return "", fmt.Errorf("%w: %s", ErrRejected, why)
	}
	if command == "" || strings.ContainsAny(command, "\r\n\x00") {
		return "", fmt.Errorf("%w: not one command", ErrRejected)
	}
	return l.exchange(command)
}

// ubus runs one call. The client's exit code is the ubus status, and only a status
// that says the call was answered counts as a definite rejection.
func (l *Local) ubus(seconds int, object, method string, args ...string) (map[string]any, error) {
	ctx, cancel := context.WithTimeout(context.Background(), time.Duration(seconds+2)*time.Second)
	defer cancel()
	var stdout bytes.Buffer
	cmd := exec.CommandContext(ctx, ubusClient, append([]string{"-s", l.UbusSocket, "-t", strconv.Itoa(seconds), "call", object, method}, args...)...)
	cmd.Stdout = &stdout
	if err := cmd.Run(); err != nil {
		var exit *exec.ExitError
		if errors.As(err, &exit) && exit.ExitCode() > 0 && exit.ExitCode() != ubusTimeout && exit.ExitCode() != ubusNoConnection {
			return nil, fmt.Errorf("%w: %s.%s: ubus status %d", ErrRejected, object, method, exit.ExitCode())
		}
		return nil, fmt.Errorf("%s.%s: %w", object, method, err)
	}
	out := map[string]any{}
	if raw := bytes.TrimSpace(stdout.Bytes()); len(raw) > 0 {
		if err := json.Unmarshal(raw, &out); err != nil {
			return nil, fmt.Errorf("%s.%s: %w", object, method, err)
		}
	}
	return out, nil
}

// Read sends one command from the fixed list.
func (l *Local) Read(command string) (string, error) {
	if !reads[command] {
		return "", fmt.Errorf("%s is not on the AT read list", command)
	}
	return l.exchange(command)
}

// Query sends one raw command, refusing anything that is not read-only.
func (l *Local) Query(command string) (string, error) {
	command = strings.TrimSpace(command)
	if why := Refused(command); why != "" {
		return "", errors.New(why)
	}
	if !ReadOnly(command) {
		return "", errors.New("this command may change the modem, so it is not sent here")
	}
	return l.exchange(strings.ToUpper(command))
}

// BasebandIdentity reads the native MediaTek identity. ATCI rewrites ATI to the
// product revision. This one fixed host command is never caller-selectable.
func (l *Local) BasebandIdentity() (string, error) {
	release, err := l.lease()
	if err != nil {
		return "", err
	}
	defer release()
	v, err := l.Call("file", "exec", `{"command":"/usr/bin/mipc_wan_cli","params":["--at_cmd","ATI"]}`)
	if err != nil {
		return "", err
	}
	code, valid := v["code"].(float64)
	raw, present := v["stdout"].(string)
	if !valid || code != 0 || !present || len(raw) > 8192 {
		return "", errors.New("native modem identity unavailable")
	}
	return raw, nil
}

// lease takes the modem lock, so that concurrent rpcd calls cannot interleave on the
// one AT channel. It is released by the kernel if this process dies.
func (l *Local) lease() (func(), error) {
	if l.LeasePath == "" {
		return func() {}, nil
	}
	f, err := os.OpenFile(l.LeasePath, os.O_CREATE|os.O_RDWR, 0o600)
	if err != nil {
		return nil, err
	}
	deadline := time.Now().Add(l.ATTimeout)
	for {
		err = syscall.Flock(int(f.Fd()), syscall.LOCK_EX|syscall.LOCK_NB)
		if err == nil {
			return func() { f.Close() }, nil
		}
		if time.Now().After(deadline) {
			f.Close()
			return nil, errors.New("the modem is busy")
		}
		time.Sleep(20 * time.Millisecond)
	}
}

// exchange sends one command over a fresh connection to the ATCI socket and reads to
// its final result.
func (l *Local) exchange(command string) (string, error) {
	release, err := l.lease()
	if err != nil {
		return "", err
	}
	defer release()
	conn, err := net.DialTimeout("unix", l.ATCISocket, l.ATTimeout)
	if err != nil {
		return "", err
	}
	defer conn.Close()
	if err := conn.SetDeadline(time.Now().Add(l.ATTimeout)); err != nil {
		return "", err
	}
	if _, err := conn.Write([]byte(command + "\r\n")); err != nil {
		return "", err
	}
	var reply strings.Builder
	buf := make([]byte, 4096)
	for reply.Len() < atResponseLimit {
		n, err := conn.Read(buf)
		reply.Write(buf[:n])
		if text := reply.String(); finalResult(text) != "" {
			if result := finalResult(text); result != "OK" {
				return text, fmt.Errorf("%w: %s: %s", ErrRejected, command, result)
			}
			return text, nil
		}
		if err != nil {
			return "", fmt.Errorf("%s: incomplete reply: %w", command, err)
		}
	}
	return "", errors.New(command + ": reply too long")
}

// finalResult considers only LF-terminated lines (including CRLF). A partial
// final code or an OK substring inside an unsolicited record is not a result.
func finalResult(text string) string {
	lines := strings.Split(text, "\n")
	for _, line := range lines[:len(lines)-1] {
		line = strings.TrimSpace(line)
		switch line {
		case "OK", "ERROR", "BUSY", "NO CARRIER", "NO ANSWER", "NO DIALTONE":
			return line
		}
		if strings.HasPrefix(line, "+CME ERROR:") || strings.HasPrefix(line, "+CMS ERROR:") {
			return line
		}
	}
	return ""
}

func finished(text string) bool { return finalResult(text) != "" }

// NativeInterfaceUp reads one interface's state from OpenWrt's netifd, which owns the
// WAN on the native release. Only this read uses the native bus; every modem call stays
// on ZTE's.
func (l *Local) NativeInterfaceUp(name string) (bool, error) {
	n := Local{UbusSocket: nativeSocket}
	out, err := n.ubus(ubusSeconds, "network.interface."+name, "status")
	if err != nil {
		return false, err
	}
	up, _ := out["up"].(bool)
	return up, nil
}
