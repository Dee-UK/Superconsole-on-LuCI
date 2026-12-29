package t830

import (
	"context"
	"encoding/json"
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
	"time"

	"modemctl/control"
	"modemctl/providers/mtkendc"
)

// Changes is the control engine and the device it drives. Nil means radio changes are
// unavailable on this install (no trusted control adapter).
type Changes struct {
	Engine *control.Engine
	Device Device
	Scan   operatorScan
	WL     whitelist
	Lists  cellLists
}

func platformChanges(path string, read func(context.Context, string) (string, error)) *Changes {
	d, err := loadControl(path)
	if err != nil {
		return nil
	}
	dev := Device{Run: platformController(d), Serving: platformServing(read)}
	scan := operatorScan{run: dev.Run, dir: filepath.Join(DataDir, scanName)}
	wl := whitelist{run: dev.Run, dir: filepath.Join(DataDir, wlName)}
	workers := wl.workers()
	workers[mtkendc.Kind] = wl.applyLTECheck
	workers[scanName] = scan.Work
	lists := cellLists{dev: dev, dir: filepath.Join(DataDir, cellListKind)}
	workers[cellListKind] = lists.Work
	return &Changes{Device: dev, Scan: scan, WL: wl, Lists: lists, Engine: &control.Engine{
		Store:  control.Store{Dir: filepath.Join(DataDir, "journal"), Keep: 20},
		Device: dev, Plans: dev.Plan, Spawn: spawn, Tick: time.Second,
		Workers: workers}}
}

// spawn starts this program detached as "job" or "guard" with the operation lock on
// fd 3. It keeps radiod's child environment, which selects this provider.
func spawn(verb, id string, lock *os.File) error {
	path, err := os.Executable()
	if err != nil {
		return err
	}
	cmd := &exec.Cmd{Path: path, Args: []string{os.Args[0], verb, id}, Env: os.Environ(), SysProcAttr: &syscall.SysProcAttr{Setsid: true}}
	if lock != nil {
		cmd.ExtraFiles = []*os.File{lock}
	}
	if err := cmd.Start(); err != nil {
		return err
	}
	return cmd.Process.Release()
}

func refused(err error) response {
	var r control.Refusal
	if errors.As(err, &r) {
		return failure(r.Code, r.Message, false)
	}
	return failure("backend_unavailable", "The operation could not start.", true)
}

type changeRequest struct {
	Kind      string         `json:"kind"`
	Data      map[string]any `json:"data"`
	StateHash string         `json:"state_hash"`
	Confirmed bool           `json:"confirmed"`
}

func decodeChange(raw string) (changeRequest, bool) {
	var c changeRequest
	if len(raw) > 32768 || json.Unmarshal([]byte(raw), &c) != nil {
		return c, false
	}
	if c.Data == nil {
		c.Data = map[string]any{}
	}
	return c, true
}

var changeKinds = map[string]bool{"cells": true, "config": true, scanName: true, control.KindRestore: true,
	mtkendc.Kind: true, "wl_build": true, "wl_clear_build": true, "wl_preview": true, "wl_deploy": true, cellListKind: true}

// runChange answers the change commands. It returns false for anything else.
func runChange(c *Changes, args []string) (response, bool) {
	unavailable := failure("unsupported", "Radio changes are not available on this modem.", false)
	switch {
	case len(args) == 1 && args[0] == "get_config":
		if c == nil {
			return unavailable, true
		}
		state, err := c.Device.Read()
		if err != nil {
			return failure("temporarily_unavailable", "The modem's settings could not be read.", true), true
		}
		return reply(c.Device.Config(state, c.Engine.HasRestoreFor(state))), true
	case len(args) == 1 && args[0] == "get_locks":
		if c == nil {
			return unavailable, true
		}
		state, err := c.Device.Read()
		if err != nil {
			return failure("temporarily_unavailable", "The modem's cell lock could not be read.", true), true
		}
		locks := c.Device.Locks(state)
		locks.LastList = c.Lists.last()
		return reply(locks), true
	case len(args) == 1 && args[0] == "get_scan":
		if c == nil {
			return unavailable, true
		}
		return reply(c.Scan.read()), true
	case len(args) == 1 && args[0] == "get_whitelist":
		if c == nil {
			return unavailable, true
		}
		return c.WL.read(), true
	case len(args) == 2 && args[0] == "plan_whitelist":
		if c == nil {
			return unavailable, true
		}
		var req struct {
			Data map[string]any `json:"data"`
		}
		if len(args[1]) > 70000 || json.Unmarshal([]byte(args[1]), &req) != nil {
			return failure("invalid_request", "The request could not be read.", false), true
		}
		if req.Data == nil {
			req.Data = map[string]any{}
		}
		if req.Data["native"] == mtkendc.Query {
			state, err := mtkendc.Exchange(c.WL.endc).Read()
			if err != nil {
				return failure("unsupported", "LTE CA reporting check unavailable.", false), true
			}
			return reply(state), true
		}
		return reply(wlValidate(req.Data, c.Device.supportedLTE())), true
	case len(args) == 1 && args[0] == "cancel_scan":
		if c == nil || c.Scan.cancel() != nil {
			return failure("backend_unavailable", "The scan could not be stopped.", true), true
		}
		return reply(map[string]any{"stopping": true}), true
	case len(args) == 1 && args[0] == "get_job":
		if c == nil {
			return reply(map[string]any{"done": true, "id": "", "kind": "none"}), true
		}
		job, err := c.Engine.Store.Snapshot()
		if err != nil {
			return failure("backend_unavailable", "The operation record could not be read.", true), true
		}
		if job == nil {
			return reply(map[string]any{"done": true, "id": "", "kind": "none"}), true
		}
		return reply(job), true
	case len(args) == 2 && (args[0] == "plan_config" || args[0] == "submit"):
		if c == nil {
			return unavailable, true
		}
		req, ok := decodeChange(args[1])
		if !ok {
			return failure("invalid_request", "The request could not be read.", false), true
		}
		if req.Kind == "" {
			req.Kind = "config"
		}
		if !changeKinds[req.Kind] {
			return failure("unsupported_change", "This change is not available.", false), true
		}
		if args[0] == "plan_config" {
			plan, err := c.Engine.Plan(req.Kind, req.Data)
			if err != nil {
				return refused(err), true
			}
			return reply(plan), true
		}
		if !req.Confirmed {
			return failure("confirmation_required", "This change needs confirmation.", false), true
		}
		job, err := c.Engine.Submit(req.Kind, req.Data, req.StateHash)
		if err != nil {
			return refused(err), true
		}
		return reply(job), true
	}
	return response{}, false
}

// runWorker is the detached job and guard processes. ok=false: not a worker command.
func runWorker(c *Changes, args []string) (code int, ok bool) {
	if len(args) != 2 || (args[0] != "job" && args[0] != "guard") {
		return 0, false
	}
	if c == nil {
		return 1, true
	}
	var err error
	if args[0] == "job" {
		err = c.Engine.Run(args[1], os.NewFile(3, "operation lock"))
	} else {
		err = c.Engine.Guard(args[1], os.NewFile(3, "guard lock"))
	}
	if err != nil {
		return 1, true
	}
	return 0, true
}
