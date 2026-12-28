package t750

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"os/exec"
	"strings"
	"testing"
)

// An idle 5G SA value as the heritage backend returned it on the E5 (shape from
// radio_status.enrich, persistent92/94, 26 Nov 2026; documentation PLMN).
const idleSA = `{"ok":true,"provider":"quectel-sdk","version":2,"value":{"observed_at":1792200000,"mode":"5G SA",
"connection":"registered","operator":{"plmn":"00101"},"gnb":12345,"mast_plmn":"00101",
"serving":[{"rat":"NR","band":"N28","channel":152690,"pci":585,"rsrp":-99,"rsrq":-11,"sinr":9}],
"carriers":[{"role":"NR PCC","rat":"NR","band":"N28","channel":152690,"pci":585,"bandwidth_mhz":10,
"activation":{"state":"primary","source":"serving cell"},"scheduling":{"state":"not_observed"},
"phy":{"paths":[{"rx":0,"rsrp":-99,"rssi":-70},{"rx":1,"rsrp":-99,"rssi":-69}]}}],
"carriers_available":true,"phy_sampled":false,"bandwidth":{"configured_mhz":10,"scheduled_mhz":0},"warnings":[]}}`

func run(t *testing.T, action, lua string, err error) map[string]any {
	t.Helper()
	runLua = func(context.Context, string, string) ([]byte, error) { return []byte(lua), err }
	var b bytes.Buffer
	if rc := v3Main(action, "{}", &b); rc != 0 {
		t.Fatalf("%s exit %d", action, rc)
	}
	var r map[string]any
	if json.Unmarshal(b.Bytes(), &r) != nil {
		t.Fatalf("not JSON: %s", b.String())
	}
	return r
}

func TestStatusIsTheBackendValue(t *testing.T) {
	r := run(t, "status", idleSA, nil)
	if r["ok"] != true || r["version"].(float64) != 3 || r["provider"] != Provider {
		t.Fatalf("envelope %v", r)
	}
	var want map[string]any
	_ = json.Unmarshal([]byte(idleSA), &want)
	w := want["value"].(map[string]any)
	w["contract"] = 2
	got, _ := json.Marshal(r["value"])
	exp, _ := json.Marshal(w)
	if !bytes.Equal(got, exp) {
		t.Fatalf("value changed:\n%s\n%s", got, exp)
	}
}

func TestStatusKeepsTheBackendRefusal(t *testing.T) {
	r := run(t, "status", `{"ok":false,"provider":"quectel-sdk","error":{"code":"capability_not_accepted"},"connection_state":"unavailable"}`, nil)
	e := r["error"].(map[string]any)
	if r["ok"] != false || e["code"] != "capability_not_accepted" {
		t.Fatalf("%v", r)
	}
}

func TestStatusWithoutBackend(t *testing.T) {
	r := run(t, "status", "", errors.New("exec: lua: not found"))
	if r["ok"] != false || r["error"].(map[string]any)["code"] != "backend_unavailable" {
		t.Fatalf("%v", r)
	}
}

func TestScanModes(t *testing.T) {
	if strings.Join(scanKinds(false), ",") != "standard" || strings.Join(scanKinds(true), ",") != "standard,accumulate" {
		t.Fatal("scan kinds must follow native scanner availability")
	}
	for mode, want := range map[string]bool{"sdk": false, "native": true, "accumulate": true} {
		if requiresNativeScan(`{"kind":"scan","data":{"backend":"`+mode+`"}}`) != want {
			t.Errorf("wrong native requirement for %s", mode)
		}
	}
}

func TestCapabilities(t *testing.T) {
	r := run(t, "capabilities", "", nil)
	v := r["value"].(map[string]any)
	f := v["features"].(map[string]any)
	if r["ok"] != true || v["contract"].(float64) != 3 || v["provider"] != Provider || len(f) != 12 ||
		f["status"].(map[string]any)["state"] != "supported" {
		t.Fatalf("%v", r)
	}
	if f["cellLock"].(map[string]any)["readback"] != false {
		t.Fatal("saved request history must not advertise modem lock readback")
	}
}

func TestControlReadsPassTheHeritageValue(t *testing.T) {
	var script, input string
	runLua = func(_ context.Context, s, in string) ([]byte, error) {
		script, input = s, in
		return []byte(`{"ok":true,"value":{"mode":19,"write_enabled":false,"groups":{"LTE":{"supported":[1,3],"allowed":[1]}}}}`), nil
	}
	var b bytes.Buffer
	if rc := v3Main("plan_config", `{"data":{"mode":3}}`, &b); rc != 0 {
		t.Fatal(rc)
	}
	if !strings.Contains(script, "c.plan(a.data)") || input != `{"data":{"mode":3}}` {
		t.Fatalf("call %q input %q", script, input)
	}
	var r map[string]any
	_ = json.Unmarshal(b.Bytes(), &r)
	if r["ok"] != true || r["value"].(map[string]any)["mode"].(float64) != 19 {
		t.Fatalf("%v", r)
	}
	r = run(t, "get_locks", `{"ok":false,"error":{"code":"radio_operation_busy"}}`, nil)
	if r["ok"] != false || r["error"].(map[string]any)["code"] != "radio_operation_busy" {
		t.Fatalf("%v", r)
	}
	if !isV3("get_whitelist") || !isV3("submit") || !isV3("get_job") || isV3("apply_config") || isV3("cell_apply") {
		t.Fatal("v3 controls")
	}
}

func TestHeritageActionsAreNotV3(t *testing.T) {
	for _, a := range []string{"cell_state", "scan_run", "wl_deploy"} {
		if isV3(a) {
			t.Fatal(a)
		}
	}
}

// The page treats a job without a finished state as still running and locks Activate.
func TestActivationRecordHasContractJobFields(t *testing.T) {
	if controlReads["get_activation"] != activationStatus {
		t.Fatal("get_activation bypasses the contract job fields")
	}
	lua, err := exec.LookPath("lua")
	if err != nil {
		t.Skip("no lua")
	}
	script := `package.preload['superconsole.cellular_activate']=function()return{status=function()return{ok=true,value={job=
{id='1-2',kind='activate',done=true,ok=false,error='failed_at_wan_up',restored=false,profile_name='P',started=1,finished=9}}}end}end
local j=(` + activationStatus + `).value.job
io.write(table.concat({j.state,j.outcome,j.detail.failed_at,tostring(j.detail.restored),j.plan.profile_name,j.history[1].at},' '))`
	out, err := exec.Command(lua, "-e", script).CombinedOutput()
	if err != nil || string(out) != "finished failed wan_up false P 9" {
		t.Fatalf("%s %v", out, err)
	}
}
