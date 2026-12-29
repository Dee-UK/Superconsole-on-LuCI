//go:build !operatortool

// Package t750 is the MediaTek T750 radio provider (Quectel SDK + MIPC helpers), heritage
// Y5 engine console. Fixed one-shot radio workflows; procd owns long operations. No HTTP
// listener. Main keeps the heritage command-line contract: one action in os.Args[1].
package t750

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"modemctl/core"
	"modemctl/drivers/y5"
	"modemctl/providers/mtkendc"
	"net/http"
	"os"
	"os/signal"
	"path/filepath"
	"strings"
	"syscall"
	"time"
)

const base = "/data/superconsole-radio"

type host struct{}

func (host) DataDir() string                              { return base }
func (host) OpenURL(string)                               {}
func (host) Reveal(string) error                          { return errors.New("not supported") }
func (host) AcquireModemOperation(string) (func(), error) { return func() {}, nil }
func (host) StartJob(_ string, fn func(func(string, ...any)) (any, error)) (map[string]any, error) {
	logs := []string{}
	v, e := fn(func(f string, a ...any) {
		if len(logs) < 200 {
			logs = append(logs, fmt.Sprintf(f, a...))
		}
	})
	return map[string]any{"done": true, "result": v, "log": logs}, e
}
func save(name string, v any) {
	b, _ := json.Marshal(v)
	p := filepath.Join(base, name)
	if os.WriteFile(p+".new", b, 0600) == nil {
		_ = os.Rename(p+".new", p)
	}
}
func emit(v any, e error) {
	out := map[string]any{"ok": e == nil, "provider": "quectel-native-console", "value": v}
	if e != nil {
		out["error"] = e.Error()
		if strings.Contains(e.Error(), "radio_operation_busy") || strings.Contains(e.Error(), "another radio operation") || strings.Contains(e.Error(), "another modem tool") {
			out["error"] = "Radio channel is busy. Try again after the current operation finishes."
			out["code"] = "radio_operation_busy"
			out["retryable"] = len(os.Args) == 2 && (os.Args[1] == "wl_state" || os.Args[1] == "cell_state" || os.Args[1] == "scan_saved")
		}
	}
	_ = json.NewEncoder(os.Stdout).Encode(out)
}

// Main runs one action and exits, exactly as the heritage superconsole-radio binary did.
func Main() {
	if os.Geteuid() == 0 && len(os.Args) >= 2 && len(os.Args) <= 3 {
		if rc, handled := v3Entry(os.Args[1], os.Args[2:]); handled {
			os.Exit(rc)
		}
	}
	if os.Geteuid() != 0 || len(os.Args) != 2 {
		os.Exit(2)
	}
	action := os.Args[1]
	routes := map[string]string{"cell_state": "/api/x/cell-lock/state", "cell_apply": "/api/x/cell-lock/apply", "wl_state": "/api/x/wl/state", "wl_validate": "/api/x/wl/expand", "wl_build": "/api/x/wl/build", "wl_packages": "/api/x/wl/packages", "wl_clear_build": "/api/x/wl/clear-package", "wl_preview": "/api/x/wl/deploy", "wl_deploy": "/api/x/wl/deploy", "scan_saved": "/api/x/network-scan", "scan_run": "/api/x/network-scan/start"}
	route, ok := routes[action]
	if !ok && action != "wl_endc_read" && action != mtkendc.Kind {
		os.Exit(2)
	}
	if e := os.MkdirAll(base, 0700); e != nil {
		os.Exit(3)
	}
	lock, e := os.OpenFile("/var/run/superconsole-radio.lock", os.O_CREATE|os.O_RDWR, 0600)
	if e != nil {
		os.Exit(3)
	}
	defer lock.Close()
	if action != "wl_validate" && action != "wl_packages" && action != "cell_state" && action != "scan_saved" {
		if e = syscall.Flock(int(lock.Fd()), syscall.LOCK_EX|syscall.LOCK_NB); e != nil {
			emit(nil, errors.New("another radio operation is running"))
			return
		}
	}
	held := map[int]*os.File{}
	if action != "wl_validate" && action != "wl_packages" && action != "cell_state" && action != "scan_saved" {
		held[0] = lock
	}
	if action != "scan_run" && action != "cell_apply" && action != "wl_validate" && action != "wl_packages" && action != "cell_state" && action != "scan_saved" {
		for i, p := range []string{"/tmp/modemctl-network-scan.lock", "/tmp/modemctl-cell-lock.lock"} {
			f, err := os.OpenFile(p, os.O_CREATE|os.O_RDWR, 0600)
			if err != nil {
				emit(nil, err)
				return
			}
			defer f.Close()
			if err = syscall.Flock(int(f.Fd()), syscall.LOCK_EX|syscall.LOCK_NB); err != nil {
				emit(nil, errors.New("another modem tool is running"))
				return
			}
			held[i+1] = f
		}
	}
	y5.SetNativeRadioLocks(held)
	input, e := io.ReadAll(io.LimitReader(os.Stdin, 32769))
	if e != nil || len(input) > 32768 {
		emit(nil, errors.New("request too large"))
		return
	}
	if len(input) == 0 {
		input = []byte("{}")
	}
	if action == "wl_endc_read" || action == mtkendc.Kind {
		x := y5.NativeEnforcement()
		if action == "wl_endc_read" {
			emit(x.Read())
			return
		}
		var req map[string]any
		if json.Unmarshal(input, &req) != nil {
			emit(nil, errors.New("invalid enforcement request"))
			return
		}
		emit(x.Apply(req), nil)
		return
	}
	if action == "wl_preview" || action == "wl_deploy" {
		var req map[string]any
		if json.Unmarshal(input, &req) != nil {
			emit(nil, errors.New("invalid request"))
			return
		}
		name, _ := req["package"].(string)
		if name == "" || filepath.Base(name) != name || filepath.Ext(name) != ".mcfopota" {
			emit(nil, errors.New("choose a built package"))
			return
		}
		input, _ = json.Marshal(map[string]any{"path": filepath.Join(base, "packages", name), "live": action == "wl_deploy", "reboot": false, "verify": false, "disable_909": req["clear"] == true, "allow_empty": req["clear"] == true})
	}
	d, e := y5.OpenNativeRadio(host{}, base)
	if e != nil {
		emit(nil, e)
		return
	}
	defer d.Close()
	handlers := map[string]func(*http.Request) (any, error){}
	d.RegisterRadioWorkflows(func(p string, h func(*http.Request) (any, error)) { handlers[p] = h })
	call := func(path string, b []byte) (any, error) {
		h := handlers[path]
		if h == nil {
			return nil, errors.New("unsupported operation")
		}
		r, _ := http.NewRequest("POST", "http://local"+path, bytes.NewReader(b))
		return h(r)
	}
	v, e := call(route, input)
	if action == "scan_run" && e == nil {
		save("scan.pid", os.Getpid())
		defer os.Remove(filepath.Join(base, "scan.pid"))
		stop := make(chan os.Signal, 1)
		signal.Notify(stop, syscall.SIGUSR1, syscall.SIGTERM)
		defer signal.Stop(stop)
		deadline := time.Now().Add(24 * time.Minute)
		stopping := false
		for {
			save("scan.json", v)
			b, _ := json.Marshal(v)
			var state struct {
				Running bool `json:"running"`
			}
			_ = json.Unmarshal(b, &state)
			if !state.Running {
				break
			}
			select {
			case <-stop:
				if !stopping {
					_, _ = call("/api/x/network-scan/stop", []byte("{}"))
					stopping = true
				}
			case <-time.After(time.Second):
			}
			v, e = call("/api/x/network-scan", []byte("{}"))
			if e != nil {
				break
			}
			if time.Now().After(deadline) && !stopping {
				_, _ = call("/api/x/network-scan/stop", []byte("{}"))
				stopping = true
			}
		}
	}
	emit(v, e)
}

var _ core.Host = host{}
