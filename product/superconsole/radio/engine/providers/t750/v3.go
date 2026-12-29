package t750

import (
	"context"
	"encoding/json"
	"io"
	"os"
	"os/exec"
	"strings"
	"time"

	"modemctl/drivers/y5"
	"modemctl/providers/mtkendc"
)

// Provider names this adapter in contract-v3 replies.
const Provider = "mediatek-t750"

// The contract-v3 reads answer from the heritage E5 backend (superconsole-t750-backend,
// product/superconsole/backends/t750), reused unchanged. radio_runtime.read() applies the
// capability gate, the SDK snapshot, the PHY/ECELL reads and its cache, and returns the
// status the accepted Y5/E5 pages used (version 2), which is the contract-v3 Status shape.
var (
	luaPath   = "/usr/bin/lua"
	luaFresh  = `os.remove('/var/run/superconsole-radio/snapshot.json');` // as after a radio job
	luaStatus = `local j=require'luci.jsonc';io.write(j.stringify(require'superconsole.radio_runtime'.read()))`
	runLua    = func(ctx context.Context, script, input string) ([]byte, error) {
		cmd := exec.CommandContext(ctx, luaPath, "-e", script)
		cmd.Stdin = strings.NewReader(input)
		return cmd.Output()
	}
)

// controlReads are the radio controls, each one heritage radio_control call (the accepted
// Modes & Locks, Network Scan and CA Whitelist backend). The reads change nothing. submit and
// cancel_scan are the heritage write path: submit validates and records the job, then
// procd runs the heritage radio-job; get_job reads its record.
var controlReads = map[string]string{
	"get_connection":  "(function()local r=require'superconsole.cellular'.read();if not r.ok then return{ok=false,error={code='temporarily_unavailable'}}end;local v=r.value.connection or{};return{ok=true,value={automatic_apn=v.automatic_apn,network_apn=v.network_apn,active_apn=v.active_apn,saved_apn=v.saved_apn,authentication=v.authentication,configured_protocol=v.protocol,source='native-cellular-observation',observed_at=r.value.observed_at}}end)()",
	"get_exploration": "require'superconsole.radio_exploration'.read(a.scope)",
	// Cellular WAN: the heritage APN profiles, activation (procd job: compare-first initial
	// attach, network.wan fields, readback) and roaming policy.
	// SIM status: the heritage cellular read's sim block (ICCID/IMSI masked to 4 digits).
	// Messages: the heritage modules. A prepared message is held root-only for 10 minutes and
	// sent once through the heritage send, its id being the request id (no retry).
	"msg_status":         "require'superconsole.messages'.status()",
	"msg_list":           "(function()local m=require'superconsole.messages';local o,l=tonumber(a.offset)or 0,tonumber(a.limit)or 25;if a.source=='received'then return m.native_messages(o,l)elseif a.source=='submissions'then return m.native_submissions(o,l)end;return m.messages(o,l)end)()",
	"msg_prepare":        "(function()local m=require'superconsole.messages';if not m.phone(a.to)then return{ok=false,error='invalid_number'}end;if not m.text(a.text)then return{ok=false,error='invalid_text'}end;local fs=require'nixio.fs';local nx=require'nixio';local d='/var/run/superconsole-messages-prepared';if not fs.lstat(d)then assert(fs.mkdir(d,'700'))end;local id=os.time()..'-'..nx.getpid();local f=assert(nx.open(d..'/'..id..'.json',nx.open_flags('wronly','creat','excl'),'600'));f:write(j.stringify({to=a.to,text=a.text,at=os.time()}));f:close();return{ok=true,value={id=id,to=a.to,text=a.text}}end)()",
	"msg_submit":         "(function()local m=require'superconsole.messages';local fs=require'nixio.fs';local p='/var/run/superconsole-messages-prepared/'..tostring(a.id or''):gsub('[^0-9-]','')..'.json';local f=io.open(p);if not f then return{ok=false,error='not_prepared'}end;local d=j.parse(f:read(4096)or'');f:close();fs.unlink(p);if type(d)~='table'or os.time()-(d.at or 0)>600 then return{ok=false,error='preparation_expired'}end;return m.send(d.to,d.text,a.id,a.confirmed)end)()",
	"msg_smsc":           "require'superconsole.messages'.set_centre(a.number,a.expected,a.confirmed)",
	"get_sim":            "(function()local r=require'superconsole.cellular'.read();return{ok=r.ok,value=type(r.value)=='table'and r.value.sim or nil,error=r.error}end)()",
	"get_profiles":       "require'superconsole.cellular_profiles'.read()",
	"save_profiles":      "require'superconsole.cellular_profiles'.save(a.data)",
	"get_activation":     activationStatus,
	"activate_profile":   "require'superconsole.cellular_activate'.submit('activate',a.id,a.revision,a.confirmed)",
	"restore_activation": "require'superconsole.cellular_activate'.submit('restore',nil,nil,a.confirmed)",
	"get_roaming":        "require'superconsole.cellular_roaming'.read()",
	"set_roaming":        "require'superconsole.cellular_roaming'.set(a.policy,a.confirmed)",
	"submit":             "c.submit(a.kind,a.data,a.confirmed)",
	"get_job":            "c.get_state('job')",
	"cancel_scan":        "c.cancel_scan()",
	"get_config":         "c.get_config()",
	"get_locks":          "c.get_state('cells')",
	"get_scan":           "c.get_state('scan')",
	"get_whitelist":      "whitelist()",
	"plan_config":        "c.plan(a.data)",
	"plan_whitelist":     "c.validate(a.data)",
}

// activationStatus gives the heritage activation record the contract-v3 job fields the
// Cellular WAN page reads. Without a state the page took every past job for a running one.
const activationStatus = `(function()
 local r=require'superconsole.cellular_activate'.status()
 local o=r.ok==true and type(r.value)=='table'and r.value.job
 if type(o)=='table'then
  local e=type(o.error)=='string'and o.error or''
  local step=e:match('^failed_at_(.+)$')or e:match('^restore_failed_at_(.+)$')
  local outcome=o.ok and'verified'or(step or e=='unstable_session')and'failed'or'unknown'
  r.value.job={id=o.id,kind=o.kind=='restore'and'cellular.restore'or'cellular.activate',
   state=o.done and'finished'or'running',outcome=o.done and outcome or nil,
   plan={profile_id=o.profile_id,profile_name=o.profile_name},
   detail={error=o.error,failed_at=step,restored=o.restored,handoff_changed=o.handoff_changed,steps=o.steps},
   history={{state=o.done and'finished'or'running',at=o.finished or o.started}}}
 end
 return r
end)()`

func isV3(action string) bool {
	_, control := controlReads[action]
	return action == "status" || action == "capabilities" || control
}

// luaControl runs one heritage radio_control call with the request on stdin and replies
// {ok, value} or {ok:false, error:{code}}.
func luaControl(call string) string {
	return `local j=require'luci.jsonc';local c=require'superconsole.radio_control'
local a=j.parse(io.read('*a')or'')or{}
local function whitelist()
 local w=c.get_state('whitelist');local p=c.get_state('packages')
 if type(w)=='table'and w.ok==true and type(w.value)=='table'then
  w.value.packages=type(p)=='table'and p.ok==true and type(p.value)=='table'and p.value.packages or{}
 end
 return w
end
local ok,v=pcall(function()return ` + call + ` end)
if ok and type(v)=='table'and v.ok==true then
 io.write(j.stringify({ok=true,value=v.value}))
else
 local code=(not ok)and tostring(v)or(type(v)=='table'and(type(v.error)=='table'and v.error.code or v.error))or'backend_unavailable'
 io.write(j.stringify({ok=false,error={code=tostring(code):sub(1,200)}}))
end`
}

type v3Error struct {
	Code      string `json:"code"`
	Message   string `json:"message"`
	Retryable bool   `json:"retryable"`
}

type v3Reply struct {
	OK       bool     `json:"ok"`
	Version  int      `json:"version"`
	Provider string   `json:"provider"`
	Value    any      `json:"value,omitempty"`
	Error    *v3Error `json:"error,omitempty"`
}

// v3Main answers one contract-v3 read on out and returns the exit code. input is the
// request's JSON arguments ("{}" when there are none).
func v3Main(action, input string, out io.Writer) int {
	var r v3Reply
	switch {
	case action == "capabilities":
		r = v3Reply{OK: true, Version: 3, Provider: Provider, Value: capabilities()}
	case action == "status":
		r = status(input)
	case action == "submit" && requiresNativeScan(input) && !y5.NativeScanAvailable():
		r = v3Reply{Version: 3, Provider: Provider, Error: &v3Error{Code: "unsupported", Message: "This modem supports Standard scans only."}}
	case controlReads[action] != "":
		r = control(controlReads[action], input)
	default:
		return 2
	}
	_ = json.NewEncoder(out).Encode(r)
	return 0
}

func requiresNativeScan(input string) bool {
	var req struct {
		Kind string
		Data struct{ Backend string }
	}
	if json.Unmarshal([]byte(input), &req) != nil || req.Kind != "scan" {
		return false
	}
	return req.Data.Backend == "accumulate" || req.Data.Backend == "native"
}

func scanKinds(native bool) []string {
	if native {
		return []string{"standard", "accumulate"}
	}
	return []string{"standard"}
}

// capabilities is the contract-v3 capability document the core composes
// (core/lib/capabilities.uc): the features this backend serves through v3 today.
func capabilities() map[string]any {
	ca := map[string]any{"state": "supported"}
	worker, _ := os.ReadFile("/usr/libexec/superconsole/radio-job")
	if strings.Contains(string(worker), mtkendc.Kind+"=") {
		ca["kinds"] = []string{"opota", mtkendc.Capability, mtkendc.FallbackCapability, mtkendc.LTECheckCapability}
		ca["write"] = "classified"
	}
	ok := map[string]any{"state": "supported"}
	pending := map[string]any{"state": "temporarily_unavailable", "reason": "integration_pending"}
	return map[string]any{
		"contract": 3, "provider": Provider, "model": "MediaTek T750 (Quectel SDK)", "modem_platform": "MediaTek T750",
		"features": map[string]any{"status": ok, "carriers": ok, "exploration": ok,
			// Read through the heritage controls (radio_control.lua); writes follow via the registry.
			"mode": ok, "bandLock": ok, "cellLock": map[string]any{"state": "supported", "readback": false},
			"scan": map[string]any{"state": "supported", "kinds": scanKinds(y5.NativeScanAvailable())}, "caWhitelist": ca,
			// The heritage classified AT transport (superconsole.at, superconsole-t750-backend).
			"at.console": map[string]any{"state": "supported", "write": "classified"},
			// The modem offers these; this build has not integrated them yet (not a hardware gap).
			"sms":                ok,
			"sim.pin":            pending,
			"sim.operatorSelect": pending},
		"measurements": map[string]any{
			"LTE":   map[string]any{"rsrp": "supported", "rsrq": "supported", "sinr": "supported", "rx_paths": "supported", "scheduling": "supported"},
			"NR_SA": map[string]any{"rsrp": "supported", "rsrq": "supported", "sinr": "supported", "rx_paths": "supported", "scheduling": "supported"},
		},
	}
}

// status reads the modem. The backend reuses a reading for up to 30 seconds unless the
// request asks for a fresh one, which the antenna search needs after each move.
func status(input string) v3Reply {
	var req struct {
		Fresh bool `json:"fresh"`
	}
	_ = json.Unmarshal([]byte(input), &req)
	script := luaStatus
	if req.Fresh {
		script = luaFresh + script
	}
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	raw, err := runLua(ctx, script, "")
	var out struct {
		OK      bool            `json:"ok"`
		Version int             `json:"version"`
		Value   json.RawMessage `json:"value"`
		Error   *struct {
			Code string `json:"code"`
		} `json:"error"`
	}
	if err != nil || json.Unmarshal(raw, &out) != nil {
		return v3Reply{Version: 3, Provider: Provider, Error: &v3Error{Code: "backend_unavailable", Message: "The radio backend did not answer.", Retryable: true}}
	}
	if !out.OK || out.Version != 2 || len(out.Value) == 0 {
		code := "temporarily_unavailable"
		if out.Error != nil && out.Error.Code != "" {
			code = out.Error.Code
		}
		return v3Reply{Version: 3, Provider: Provider, Error: &v3Error{Code: code, Message: "Radio status is unavailable (" + code + ").", Retryable: true}}
	}
	// The payload is the accepted heritage status (radio_status.enrich, version 2); it says so,
	// and the views render it with the heritage reader. Nothing is reshaped or dropped.
	var value map[string]any
	if json.Unmarshal(out.Value, &value) != nil {
		return v3Reply{Version: 3, Provider: Provider, Error: &v3Error{Code: "backend_unavailable", Message: "The radio backend gave no status.", Retryable: true}}
	}
	value["contract"] = 2
	return v3Reply{OK: true, Version: 3, Provider: Provider, Value: value}
}

func control(call, input string) v3Reply {
	ctx, cancel := context.WithTimeout(context.Background(), 60*time.Second)
	defer cancel()
	raw, err := runLua(ctx, luaControl(call), input)
	var out struct {
		OK    bool            `json:"ok"`
		Value json.RawMessage `json:"value"`
		Error *struct {
			Code string `json:"code"`
		} `json:"error"`
	}
	if err != nil || json.Unmarshal(raw, &out) != nil {
		return v3Reply{Version: 3, Provider: Provider, Error: &v3Error{Code: "backend_unavailable", Message: "The radio backend did not answer.", Retryable: true}}
	}
	if !out.OK {
		code := "temporarily_unavailable"
		if out.Error != nil && out.Error.Code != "" {
			code = out.Error.Code
		}
		return v3Reply{Version: 3, Provider: Provider, Error: &v3Error{Code: code, Message: code, Retryable: true}}
	}
	return v3Reply{OK: true, Version: 3, Provider: Provider, Value: out.Value}
}

// v3Entry runs a v3 read when the action is one; it reports whether it handled it.
// args[0], when present, is the request's JSON arguments.
func v3Entry(action string, args []string) (int, bool) {
	if !isV3(action) {
		return 0, false
	}
	input := "{}"
	if len(args) > 0 && json.Valid([]byte(args[0])) {
		input = args[0]
	}
	return v3Main(action, input, os.Stdout), true
}
