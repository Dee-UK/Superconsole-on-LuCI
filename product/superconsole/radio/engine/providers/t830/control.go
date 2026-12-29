package t830

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"io"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"
	"time"
)

// ControlPath declares the platform's typed control adapter. Like the reader it is owned
// by the platform package; the provider runs only fixed operation names with validated
// arguments and never passes caller text to the modem.
const ControlPath = "/usr/share/modem-runtime/t830-control.json"

type controlDeclaration struct {
	Schema   int      `json:"schema"`
	Control  string   `json:"control"`
	SIMSlots []string `json:"sim_slots"`
}

func loadControl(path string) (controlDeclaration, error) {
	var d controlDeclaration
	f, err := regular(path)
	if err != nil {
		return d, err
	}
	defer f.Close()
	b, err := io.ReadAll(io.LimitReader(f, 4097))
	if err != nil || len(b) > 4096 {
		return d, errors.New("invalid T830 control declaration size")
	}
	dec := json.NewDecoder(bytes.NewReader(b))
	dec.DisallowUnknownFields()
	if dec.Decode(&d) != nil || dec.Decode(new(any)) != io.EOF || d.Schema != 1 {
		return d, errors.New("invalid T830 control declaration")
	}
	if !filepath.IsAbs(d.Control) || filepath.Clean(d.Control) != d.Control || strings.ContainsAny(d.Control, "\x00\r\n") {
		return d, errors.New("invalid T830 control path")
	}
	if len(d.SIMSlots) > 2 {
		return d, errors.New("invalid T830 SIM slot list")
	}
	seen := map[string]bool{}
	for _, s := range d.SIMSlots {
		if (s != "1" && s != "2") || seen[s] {
			return d, errors.New("invalid T830 SIM slot list")
		}
		seen[s] = true
	}
	c, err := regular(d.Control)
	if err != nil {
		return d, err
	}
	defer c.Close()
	if fi, err := c.Stat(); err != nil || fi.Mode().Perm()&0100 == 0 {
		return d, errors.New("T830 control adapter is not executable")
	}
	return d, nil
}

// controller runs one typed operation: "sim-slot" or "set-sim-slot N".
type controller func(ctx context.Context, op string, arg string) (string, error)

func platformController(d controlDeclaration) controller {
	return func(ctx context.Context, op, arg string) (string, error) {
		argv, err := controlArgs(op, arg)
		if err != nil {
			return "", err
		}
		// The caller's deadline bounds the operation (a cell lock restarts the radio and
		// takes longer); 30 s when it set none.
		if _, set := ctx.Deadline(); !set {
			var cancel context.CancelFunc
			ctx, cancel = context.WithTimeout(ctx, 30*time.Second)
			defer cancel()
		}
		cmd := exec.CommandContext(ctx, d.Control, argv...)
		out := boundedOutput{limit: maxReply}
		if op == "scan-cells" || op == "wl-read" || op == "sms-list" {
			// Two MIPC reply frames, or two packages, of at most 64 KiB each as hex.
			out.limit = maxSurveyReply
		}
		cmd.Stdout = &out
		// The adapter runs in its own process group, and a timeout ends the whole group:
		// on hardware (8 Dec) a killed adapter left its port reader holding the control
		// lock, and every later operation waited on it.
		cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
		cmd.Cancel = func() error { return syscall.Kill(-cmd.Process.Pid, syscall.SIGKILL) }
		cmd.WaitDelay = 250 * time.Millisecond
		if err := cmd.Run(); err != nil {
			return "", err
		}
		return strings.TrimSpace(out.buffer.String()), nil
	}
}

// controlArgs is the closed set of adapter operations; every argument is a bounded
// decimal number or mask from a fixed position. The AT prompt's read is the one
// exceptions: a classified AT prompt command (at.go), which the adapter checks again.
func controlArgs(op, arg string) ([]string, error) {
	args := strings.Fields(arg)
	all := func(n int) bool {
		if len(args) != n {
			return false
		}
		for _, a := range args {
			if !digits(a) {
				return false
			}
		}
		return true
	}
	switch {
	case (op == "sim-slot" || op == "state" || op == "bands-supported" || op == "hybrid-supported" || op == "firmware" || op == "sim-info" || op == "scan-operators") && arg == "":
		return []string{op}, nil
	case (op == "sms-status" || op == "sms-list") && arg == "":
		return []string{op}, nil
	case op == "sms-send" && smsPDUArg(args):
		return append([]string{op}, args...), nil
	case op == "sms-smsc" && smsPhone.MatchString(arg):
		return []string{op, arg}, nil
	case op == "sms-delete" && all(1) && len(arg) <= 3:
		return []string{op, arg}, nil
	case op == "reselect" && arg == "":
		return []string{op}, nil
	case op == "cell-list" && listFrameHex(arg):
		return []string{op, arg}, nil
	case op == "endc-check" && (arg == "read" || arg == "enable" || arg == "disable" || arg == "status" || arg == "flight" || arg == "resume"):
		return []string{op, arg}, nil
	case op == "wl-state" && arg == "":
		return []string{op}, nil
	case (op == "wl-read" || op == "wl-restore") && all(1) && sbpidArg(args[0]):
		return append([]string{op}, args...), nil
	case op == "wl-install" && len(args) == 2 && sbpidArg(args[0]) && packageHex(args[1]):
		return append([]string{op}, args...), nil
	case op == "wl-flag" && (arg == "0" || arg == "1"):
		return []string{op, arg}, nil
	case op == "scan-stop" && arg == "":
		return []string{op}, nil
	case op == "scan-cells" && all(2) && (args[0] == "4" || args[0] == "128") && surveyTime(args[1]):
		return append([]string{op}, args...), nil
	case op == "set-sim-slot" && (arg == "1" || arg == "2"):
		return []string{op, arg}, nil
	case op == "set-cell-lock" && arg == "0":
		return []string{op, "0"}, nil
	case op == "set-cell-lock" && all(3) && (args[0] == "7" || args[0] == "11"):
		return append([]string{op}, args...), nil
	case op == "set-mode" && all(1) && (arg == "3" || arg == "15" || arg == "19" || arg == "21"):
		return []string{op, arg}, nil
	case op == "set-mode-sa" && all(2) && (args[0] == "15" || args[0] == "19") && (args[1] == "0" || args[1] == "1"):
		return append([]string{op}, args...), nil
	case op == "set-bands" && all(10):
		return append([]string{op}, args...), nil
	case op == "set-nr-bands" && len(args) == 1 && packedHex(args[0]):
		return []string{op, args[0]}, nil
	case op == "at-read" && atReadOnly(arg):
		// The AT prompt's two operations carry a command, classified first (at.go).
		return []string{op, arg}, nil
	case op == "at-write" && arg != "" && atLine(arg) == arg && atRefused(arg) == "":
		return []string{op, arg}, nil
	}
	return nil, errors.New("unknown T830 control operation")
}

// simSlots reports the declared slots; nil means the control interface is unavailable.
type simControl struct {
	slots []string
	run   controller
}

func platformSIM(path string) *simControl {
	d, err := loadControl(path)
	if err != nil || len(d.SIMSlots) < 2 {
		return nil
	}
	return &simControl{slots: d.SIMSlots, run: platformController(d)}
}

func (c *simControl) declared(slot string) bool {
	for _, s := range c.slots {
		if s == slot {
			return true
		}
	}
	return false
}

func getSIM(c *simControl) response {
	if c == nil {
		return failure("unsupported", "SIM slot selection is not available on this modem.", false)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	slot, err := c.run(ctx, "sim-slot", "")
	if err != nil || !c.declared(slot) {
		return failure("temporarily_unavailable", "The active SIM slot could not be read.", true)
	}
	value := map[string]any{"slot": map[string]any{"active": slot, "available": c.slots}}
	for k, v := range c.info() {
		value[k] = v
	}
	return reply(value)
}

// info is the SIM status the Cellular Network page shows. The adapter returns only the
// last four digits of the ICCID and IMSI; they are shown masked.
func (c *simControl) info() map[string]any {
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	out, err := c.run(ctx, "sim-info", "")
	if err != nil {
		return nil
	}
	return simInfo(out)
}

func simInfo(out string) map[string]any {
	v := map[string]any{}
	for _, line := range strings.Split(out, "\n") {
		k, val, _ := strings.Cut(strings.TrimSpace(line), "=")
		switch k {
		case "status":
			if val == "READY" {
				v["status"] = "ready"
			} else if val != "" && len(val) <= 16 {
				v["status"] = strings.ToLower(val)
			}
		case "cops":
			f := strings.Split(val, ",")
			if len(f) > 0 {
				switch strings.TrimSpace(f[0]) {
				case "0":
					v["selection"] = "automatic"
				case "1":
					v["selection"] = "manual"
				case "4":
					v["selection"] = "manual, automatic fallback"
				}
			}
			if len(f) >= 3 {
				if plmn := strings.Trim(strings.TrimSpace(f[2]), `"`); len(plmn) >= 5 && len(plmn) <= 6 && digitString(plmn) {
					v["plmn"] = plmn
				}
			}
		case "cnum":
			number, kind, _ := strings.Cut(val, ",")
			number = strings.TrimPrefix(number, "+")
			if number != "" && len(number) <= 20 && digitString(number) {
				if kind == "145" {
					number = "+" + number
				}
				v["telephone_numbers"] = []string{number}
			}
		case "iccid4":
			if len(val) == 4 && digitString(val) {
				v["iccid"] = "•••• " + val
			}
		case "imsi4":
			if len(val) == 4 && digitString(val) {
				v["imsi"] = "•••• " + val
			}
		}
	}
	return v
}

func digitString(s string) bool {
	for _, r := range s {
		if r < '0' || r > '9' {
			return false
		}
	}
	return s != ""
}

// firmware is the modem firmware revision; the adapter reads it once per boot.
func (c *simControl) firmware() string {
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	out, err := c.run(ctx, "firmware", "")
	if err != nil || len(out) > 80 {
		return ""
	}
	return strings.TrimSpace(out)
}

type setSlotRequest struct {
	Slot      string `json:"slot"`
	Confirmed bool   `json:"confirmed"`
}

// setSIMSlot changes the mapped SIM slot and reports a verified readback. The data call
// drops while the modem changes SIM; reconnecting is netifd's job, not the provider's.
func setSIMSlot(c *simControl, raw string) response {
	if c == nil {
		return failure("unsupported", "SIM slot selection is not available on this modem.", false)
	}
	var a setSlotRequest
	dec := json.NewDecoder(strings.NewReader(raw))
	dec.DisallowUnknownFields()
	if len(raw) > 256 || dec.Decode(&a) != nil || !c.declared(a.Slot) {
		return failure("invalid_request", "Choose one of the modem's SIM slots.", false)
	}
	if !a.Confirmed {
		return failure("confirmation_required", "Confirm the SIM change; the cellular connection drops while the modem changes SIM.", false)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 25*time.Second)
	defer cancel()
	slot, err := c.run(ctx, "set-sim-slot", a.Slot)
	if err != nil || slot != a.Slot {
		return failure("not_verified", "The modem did not confirm the SIM change. Read the SIM status before trying again.", false)
	}
	return reply(map[string]any{"slot": slot, "outcome": "verified"})
}

// packedHex is a packed band mask: 1 to 4 words of eight upper-case hex digits.
func packedHex(s string) bool {
	if len(s) < 8 || len(s) > 32 || len(s)%8 != 0 {
		return false
	}
	for _, r := range s {
		if (r < '0' || r > '9') && (r < 'A' || r > 'F') {
			return false
		}
	}
	return true
}

// surveyTime is a survey's per-radio time: 10 to 180 seconds.
func surveyTime(s string) bool {
	n, err := strconv.Atoi(s)
	return err == nil && digits(s) && n >= 10 && n <= 180
}

// sbpidArg is an operator profile number: 0 to 65535.
func sbpidArg(s string) bool {
	n, err := strconv.Atoi(s)
	return err == nil && digits(s) && n <= 65535
}

// packageHex is a whitelist package as lower-case hex: 112 bytes to 32 KiB, starting
// with the OP-OTA v4 outer magic. The adapter checks the same bounds.
func packageHex(s string) bool {
	if len(s)%2 != 0 || len(s) < 224 || len(s) > 65536 || !strings.HasPrefix(s, "04000100") {
		return false
	}
	for _, r := range s {
		if (r < '0' || r > '9') && (r < 'a' || r > 'f') {
			return false
		}
	}
	return true
}

// listFrameHex is a MIPC cell-list request (0x44d) as lower-case hex, bounded to what
// the helper accepts. celllist.Frame builds it; the adapter checks the same shape.
func listFrameHex(s string) bool {
	if len(s)%2 != 0 || len(s) < 64 || len(s) > 48000 || !strings.HasPrefix(s, "84195424") {
		return false
	}
	for _, r := range s {
		if (r < '0' || r > '9') && (r < 'a' || r > 'f') {
			return false
		}
	}
	return true
}
