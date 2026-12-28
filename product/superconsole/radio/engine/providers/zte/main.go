// Command sc-radio-mc7510 is the MC7510 radio adapter, run by rpcd once per call. It
// holds no state between calls, and has no daemon, listener, login or session. The
// rpcd object is the name it was run as, so one binary serves several objects through
// links in /usr/libexec/rpcd.
//
// Every change goes through control, and a type of change exists only once it is
// named in the enabled file, so a new install changes nothing. superconsole.openwrt.get_radio
// answers in contract v2 during the Y5's transition. See docs/RADIO-CONTRACT.md.
package zte

import (
	"encoding/json"
	"errors"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
	"time"

	"modemctl/contract"
	"modemctl/control"
	"modemctl/mc7510/celllist"
	"modemctl/mc7510/cellular"
	"modemctl/mc7510/modem"
	"modemctl/mc7510/read"
	"modemctl/mc7510/whitelist"
	"modemctl/mipc/scan"
	"modemctl/mtkphy"
)

const (
	maxRequest  = 32768
	releaseFile = "/opt/sc-host/release"
	eventsFile  = "/opt/sc-host/log/events.log"
	eventsKept  = 40
)

// engine runs changes, device says which are enabled, and surveys and lists are the
// scan and whitelist stores.
var (
	engine *control.Engine
	device changeGate
	scans  *scan.Runner
	lists  *whitelist.Store
	// lockLists is the native multi-cell lock.
	lockLists *celllist.Runner
)

// changeGate is what the adapter asks about enabled changes.
type changeGate interface {
	Allowed(kind string) bool
	Actions() []string
	Annotate(*contract.Config)
	AnnotateLocks(*contract.Locks)
	RawCommand(command string) (string, error)
}

type arguments map[string]any

func (a arguments) text(key string) string {
	v, _ := a[key].(string)
	return v
}

type handler func(modem.Modem, arguments) any

func ok(v any) contract.Reply {
	return contract.Reply{OK: true, Version: contract.Version, Provider: read.Provider, Value: v}
}

func failure(code, message string) contract.Reply {
	return contract.Reply{OK: false, Version: contract.Version, Provider: read.Provider, Error: &contract.Error{Code: code, Message: message}}
}

func answer(v any, err error) any {
	if err != nil {
		return failure("backend_unavailable", "The modem did not answer.")
	}
	return ok(v)
}

func status(m modem.Modem, _ arguments) any {
	return answer(read.Status(m, time.Now().Unix()))
}

func actions() []string {
	if device == nil {
		return []string{}
	}
	return device.Actions()
}

func capabilities(m modem.Modem, _ arguments) any { return ok(read.Capabilities(m, actions())) }

func config(m modem.Modem, _ arguments) any {
	c, err := read.Config(m)
	if err == nil && device != nil {
		device.Annotate(&c)
		c.CanRestore = c.WriteEnabled && engine.HasRestore()
	}
	return answer(c, err)
}

func locks(m modem.Modem) any {
	l, err := read.Locks(m)
	if err == nil && device != nil {
		device.AnnotateLocks(&l)
	}
	if err == nil && lockLists != nil {
		l.LastList = lockLists.Last()
	}
	return answer(l, err)
}

// state answers the shared pages' area reads.
func state(m modem.Modem, a arguments) any {
	switch a.text("area") {
	case "capabilities":
		return ok(read.Capabilities(m, actions()))
	case "cells":
		return locks(m)
	case "neighbours":
		return answer(read.Neighbours(m))
	case "whitelist":
		if lists != nil {
			return answer(lists.Read())
		}
		return answer(read.Whitelist(m))
	case "antenna":
		return answer(read.Antenna(m))
	case "cellular":
		w, ok := m.(modem.Writer)
		if !ok {
			return failure("backend_unavailable", "Cellular provider unavailable.")
		}
		return answer((cellular.Device{M: w, Dir: "/opt/sc-host/site/cellular"}).Summary())
	case "diagnostics":
		return ok(read.Diagnostics(m, releaseFile, eventsFile, eventsKept))
	case "job":
		return latestJob()
	case "scan":
		if scans != nil {
			return ok(scans.Read())
		}
		return ok(map[string]any{"cells": []any{}, "running": false})
	case "packages":
		if lists != nil {
			return ok(lists.Packages())
		}
		return ok(map[string]any{"packages": []any{}})
	}
	return failure("unsupported_read", "This area is not available.")
}

func classify(_ modem.Modem, a arguments) any {
	c := a.text("command")
	return ok(map[string]any{"read_only": modem.ReadOnly(c), "refused": modem.Refused(c)})
}

// atRead sends a raw read. Being refused and getting no answer are different things:
// a command the modem ignores reaches the time limit, which says nothing about it.
func atRead(m modem.Modem, a arguments) any {
	c := a.text("command")
	if !modem.ReadOnly(c) {
		why := modem.Refused(c)
		if why == "" {
			why = "This command may change the modem, so it is not sent here."
		}
		return failure("at_refused", why)
	}
	text, err := m.Query(c)
	if err != nil {
		return failure("at_failed", "The modem gave no complete answer to this command.")
	}
	return ok(contract.ATResult{Command: c, Response: text, ReadOnly: true})
}

// latestJob is the newest change. Asking is also what notices one that was interrupted.
func latestJob() any {
	if engine != nil {
		job, err := engine.Latest()
		if err != nil {
			return failure("backend_unavailable", "The operation record could not be read.")
		}
		if job != nil {
			return ok(job)
		}
	}
	return ok(map[string]any{"done": true, "id": "", "kind": "none"})
}

func refused(err error) any {
	var r control.Refusal
	if errors.As(err, &r) {
		return failure(r.Code, r.Message)
	}
	return failure("backend_unavailable", "The operation could not start.")
}

func requestData(a arguments) map[string]any {
	data, _ := a["data"].(map[string]any)
	return data
}

func planConfig(_ modem.Modem, a arguments) any {
	kind := a.text("kind")
	if kind == "" {
		kind = "config"
	}
	plan, err := engine.Plan(kind, requestData(a))
	if err != nil {
		return refused(err)
	}
	return ok(plan)
}

func submit(_ modem.Modem, a arguments) any {
	if confirmed, _ := a["confirmed"].(bool); !confirmed {
		return failure("confirmation_required", "This change needs confirmation.")
	}
	job, err := engine.Submit(a.text("kind"), requestData(a), a.text("state_hash"))
	if err != nil {
		return refused(err)
	}
	return ok(job)
}

func cancelScan(modem.Modem, arguments) any {
	if scans == nil || scans.Cancel() != nil {
		return failure("backend_unavailable", "The scan could not be stopped.")
	}
	return ok(map[string]any{"stopping": true})
}

// validateWhitelist is the editor's check, which needs no modem.
func validateWhitelist(_ modem.Modem, a arguments) any {
	data := requestData(a)
	text, _ := data["text"].(string)
	expand, _ := data["expand"].(bool)
	strict, _ := data["strict"].(bool)
	minUL, _ := data["minul"].(float64)
	maxUL, _ := data["maxul"].(float64)
	return ok(whitelist.Validate(text, expand, strict, int(minUL), int(maxUL)))
}

// atWrite sends what the Diagnostics slider allows. The page's slider sets allow_write,
// and this is the check that it was set.
func atWrite(_ modem.Modem, a arguments) any {
	if device == nil || !device.Allowed("at_write") {
		return failure("not_enabled", "Write commands are not enabled on this modem yet.")
	}
	if allow, _ := a["allow_write"].(bool); !allow {
		return failure("confirmation_required", "Write commands need the slider.")
	}
	c := a.text("command")
	if why := modem.Refused(c); why != "" {
		return failure("at_refused", why)
	}
	text, err := engine.Direct("at", c, func() (string, error) { return device.RawCommand(c) })
	var r control.Refusal
	switch {
	case errors.As(err, &r):
		return failure(r.Code, r.Message)
	case errors.Is(err, control.ErrRefused):
		return ok(contract.ATResult{Command: c, Response: text})
	case err != nil:
		return failure("at_failed", "The modem gave no complete answer, so the effect is not known.")
	}
	return ok(contract.ATResult{Command: c, Response: text})
}

// interfaces passes the production netifd dump through unchanged, or an empty list.
func interfaces(m modem.Modem, _ arguments) any {
	dump, err := m.Call("network.interface", "dump")
	if err != nil {
		return map[string]any{"interface": []any{}}
	}
	return dump
}

type method struct {
	schema map[string]any
	run    handler
}

var none = map[string]any{}

var objects = map[string]map[string]method{
	"superconsole.radio": {
		"get_capabilities":   {none, capabilities},
		"get_status":         {none, status},
		"get_exploration":    {map[string]any{"scope": ""}, exploration},
		"get_config":         {none, config},
		"get_state":          {map[string]any{"area": ""}, state},
		"at_classify":        {map[string]any{"command": ""}, classify},
		"at_read":            {map[string]any{"command": ""}, atRead},
		"validate_whitelist": {map[string]any{"data": none}, validateWhitelist},
	},
	"superconsole.openwrt": {"get_radio": {none, status}},
	"network.interface":    {"dump": {none, interfaces}},
}

// changes joins the radio object only when there is an engine to run them.
var changes = map[string]method{
	"plan_config": {map[string]any{"kind": "", "data": none}, planConfig},
	"submit":      {map[string]any{"kind": "", "data": none, "state_hash": "", "confirmed": true}, submit},
	"at_write":    {map[string]any{"command": "", "allow_write": true}, atWrite},
	"cancel_scan": {none, cancelScan},
}

// offered is an object's methods in this build.
func offered(object string) map[string]method {
	if engine == nil || object != "superconsole.radio" {
		return objects[object]
	}
	all := map[string]method{}
	for name, m := range objects[object] {
		all[name] = m
	}
	for name, m := range changes {
		all[name] = m
	}
	return all
}

// spawn starts this program detached, under the name it was run as, because the name
// selects the object. With no stdio it cannot hold rpcd's pipes open.
func spawn(verb, id string, lock *os.File) error {
	path, err := os.Executable()
	if err != nil {
		return err
	}
	name := os.Args[0]
	if filepath.Base(name) == "superconsole-radiod" && os.Getenv("SUPERCONSOLE_RADIOD_CHILD") == "1" {
		// The protected worker keeps the original object dispatch and inherited operation lock.
		name = "superconsole.radio"
	}
	cmd := &exec.Cmd{Path: path, Args: []string{name, verb, id}, Env: os.Environ(), SysProcAttr: &syscall.SysProcAttr{Setsid: true}}
	if lock != nil {
		cmd.ExtraFiles = []*os.File{lock}
	}
	if err := cmd.Start(); err != nil {
		return err
	}
	return cmd.Process.Release()
}

func reply(v any) { _ = json.NewEncoder(os.Stdout).Encode(v) }

// run answers rpcd's two calls: `list`, and `call METHOD` with arguments on stdin.
func run(object string, args []string, stdin io.Reader, m modem.Modem) int {
	methods := offered(object)
	switch {
	case methods == nil:
		return 2
	case engine != nil && len(args) == 1 && args[0] == "recover-cellular":
		job, err := engine.Latest()
		if err != nil {
			return 1
		}
		if job != nil && !job.Done {
			return 0
		}
		if !device.Allowed("roaming") {
			return 0
		}
		d := cellular.Device{M: m.(modem.Writer), Dir: "/opt/sc-host/site/cellular"}
		allowed, exists, err := d.SavedRoaming()
		if err != nil {
			return 1
		}
		if !exists {
			return 0
		}
		plan, err := engine.Plan("roaming", map[string]any{"allowed": allowed})
		if err != nil {
			var refusal control.Refusal
			if errors.As(err, &refusal) && refusal.Code == "no_change" {
				return 0
			}
			return 1
		}
		_, err = engine.Submit("roaming", map[string]any{"allowed": allowed}, plan.StateHash)
		if err != nil {
			return 1
		}
		return 0
	case engine != nil && len(args) == 2 && args[0] == "job":
		if engine.Run(args[1], os.NewFile(3, "operation lock")) != nil {
			return 1
		}
		return 0
	case engine != nil && len(args) == 2 && args[0] == "guard":
		if engine.Guard(args[1], os.NewFile(3, "guard lock")) != nil {
			return 1
		}
		return 0
	case len(args) == 1 && args[0] == "list":
		list := map[string]any{}
		for name, method := range methods {
			list[name] = method.schema
		}
		reply(list)
		return 0
	case len(args) == 2 && args[0] == "call":
		method, known := methods[args[1]]
		if !known {
			return 2
		}
		in := arguments{}
		raw, _ := io.ReadAll(io.LimitReader(stdin, maxRequest+1))
		if len(raw) > maxRequest || (len(raw) > 0 && json.Unmarshal(raw, &in) != nil) {
			reply(failure("invalid_request", "The request could not be read."))
			return 0
		}
		reply(method.run(m, in))
		return 0
	}
	return 2
}

// Main is the heritage sc-radio-mc7510 entry point: the rpcd object is the name the
// program was run as (os.Args[0]); detached jobs re-execute the same executable.
func Main() {
	m, ok := open()
	if !ok {
		os.Exit(2)
	}
	object := filepath.Base(os.Args[0])
	if object == "superconsole-radiod" && os.Getenv("SUPERCONSOLE_RADIOD_CHILD") == "1" {
		os.Exit(runCommon(os.Stdout, os.Args[1:], m))
	}
	os.Exit(run(object, os.Args[1:], os.Stdin, m))
}

func exploration(m modem.Modem, a arguments) any {
	scope, _ := a["scope"].(string)
	v, err := mtkphy.CollectExploration(m.Read, scope, false)
	return answer(v, err)
}
