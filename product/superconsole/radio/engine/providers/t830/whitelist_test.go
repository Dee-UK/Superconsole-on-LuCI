package t830

import (
	"context"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"errors"
	"strings"
	"testing"

	"modemctl/contract"
	"modemctl/control"
	"modemctl/mtkca"
	"modemctl/providers/mtkendc"
)

// fakeIsland simulates the adapter's whitelist operations: the modem's flag and running
// list, the island package and the kept stock copy. All bytes are synthetic.
type fakeIsland struct {
	sbpid          int
	flag           string
	running        string
	current, stock []byte
	ops            []string
	failInstall    bool
}

func wlHeader() []byte {
	b := make([]byte, 72)
	binary.LittleEndian.PutUint32(b, 0x10004)
	binary.LittleEndian.PutUint32(b[4:], 72)
	binary.LittleEndian.PutUint16(b[8:], 0xaacc)
	b[11] = 16
	binary.LittleEndian.PutUint32(b[12:], 0x1000b)
	binary.LittleEndian.PutUint32(b[16:], 12)
	copy(b[20:], "OP-OTA")
	binary.LittleEndian.PutUint32(b[32:], 0xee0a)
	binary.LittleEndian.PutUint32(b[36:], 1)
	binary.LittleEndian.PutUint32(b[40:], 0x409)
	copy(b[44:], "2026.0101.0000000.0000.00.0")
	return b
}

func newIsland(t *testing.T) *fakeIsland {
	stock, err := mtkca.BuildClearPackage(wlHeader(), 11)
	if err != nil {
		t.Fatal(err)
	}
	return &fakeIsland{sbpid: 11, flag: "0", running: "", current: stock}
}

func (f *fakeIsland) run(t *testing.T) controller {
	return func(_ context.Context, op, arg string) (string, error) {
		if _, err := controlArgs(op, arg); err != nil {
			t.Fatalf("adapter would refuse %s: %v", op, err)
		}
		f.ops = append(f.ops, op)
		args := strings.Fields(arg)
		switch op {
		case "bands-supported":
			return "0,0,524293,0,0,0,0,0,0,0", nil
		case "wl-state":
			return "sbpid=11\nflag=" + f.flag + "\necasw=1\n--ecacomb--\n+ECACOMB: \"" + f.running + "\"\nOK", nil
		case "wl-read":
			return "current " + hex.EncodeToString(f.current) + "\nstock " + hex.EncodeToString(f.stock), nil
		case "wl-install":
			if f.failInstall {
				return "", errors.New("exit status 1")
			}
			if f.stock == nil {
				f.stock = f.current
			}
			f.current, _ = hex.DecodeString(args[1])
			sum := sha256.Sum256(f.current)
			return "sha256=" + hex.EncodeToString(sum[:]), nil
		case "wl-flag":
			f.flag = arg
			return "flag=" + arg, nil
		}
		return "", errors.New("unexpected " + op)
	}
}

func task(data map[string]any) control.Task {
	return control.Task{Data: data, Progress: func(string) {}}
}

func TestWhitelistBuildDeployClear(t *testing.T) {
	f := newIsland(t)
	w := whitelist{run: f.run(t), dir: t.TempDir()}

	r := w.read()
	st := r.Value.(map[string]any)["state"].(WLState)
	if !r.OK || st.ActiveSBPID != 11 || st.Feature909 != "off" || st.RunningCombos != 0 || st.OndiskPackageCombos == nil || *st.OndiskPackageCombos != 0 || !st.Cleared || st.Result != "CLEAR" {
		t.Fatalf("initial state %+v", st)
	}

	// Grammar is checked at plan time and again by the job.
	if _, err := wlPlan("wl_build", map[string]any{"text": "1A-3A\n3A-99A", "strict": true}, []int{1, 3, 20}); err == nil {
		t.Fatal("unknown band accepted in strict mode")
	}
	if v := wlValidate(map[string]any{"text": "1A-3A\n3A-20A", "strict": true}, []int{1, 3, 20}); v.Error != "" || len(v.Combos) != 2 || !v.Size.Fits {
		t.Fatalf("validation %+v", v)
	}
	out := w.work("wl_build", task(map[string]any{"text": "1A-3A\n3A-20A", "strict": true, "name": "test-list"}))
	if out.Result != contract.ResultVerified {
		t.Fatalf("build %+v", out)
	}
	pk := w.packages()
	if len(pk) != 1 || pk[0].Name != "test-list" || pk[0].Info == nil || pk[0].Info.ComboCount != 2 || pk[0].Info.SBPID != 11 {
		t.Fatalf("packages %+v", pk)
	}
	if out := w.work("wl_build", task(map[string]any{"text": "1A-3A", "name": "test-list"})); out.Result != contract.ResultFailed {
		t.Fatalf("duplicate name %+v", out)
	}

	if out := w.work("wl_preview", task(map[string]any{"package": "test-list"})); out.Result != contract.ResultAcknowledged || len(f.ops) == 0 || f.ops[len(f.ops)-1] == "wl-install" {
		t.Fatalf("preview %+v %v", out, f.ops)
	}
	f.ops = nil
	out = w.work("wl_deploy", task(map[string]any{"package": "test-list"}))
	if out.Result != contract.ResultAcknowledged || f.flag != "1" || f.stock == nil {
		t.Fatalf("deploy %+v flag %s", out, f.flag)
	}
	if strings.Join(f.ops, ",") != "wl-state,wl-read,wl-install,wl-flag" {
		t.Fatalf("deploy order %v", f.ops)
	}
	// Not applied until the modem restarts and runs the list.
	if st := w.read().Value.(map[string]any)["state"].(WLState); st.Applied || *st.OndiskPackageCombos != 2 || st.Feature909 != "on" || !st.StockKept {
		t.Fatalf("after install %+v", st)
	}
	f.running = "1A-3A;3A-20A"
	if st := w.read().Value.(map[string]any)["state"].(WLState); !st.Applied || st.Result != "APPLIED" || st.RunningCombos != 2 {
		t.Fatalf("after restart %+v", st)
	}

	// The clear package is the kept stock package; installing it turns the flag off first.
	if out := w.work("wl_clear_build", task(map[string]any{})); out.Result != contract.ResultVerified {
		t.Fatalf("clear build %+v", out)
	}
	var clear string
	for _, p := range w.packages() {
		if p.Info != nil && p.Info.ClearBytes > 0 {
			clear = p.Name
		}
	}
	f.ops = nil
	if out := w.work("wl_deploy", task(map[string]any{"package": clear})); out.Result != contract.ResultAcknowledged || f.flag != "0" {
		t.Fatalf("clear deploy %+v flag %s", out, f.flag)
	}
	if strings.Join(f.ops, ",") != "wl-state,wl-read,wl-flag,wl-install" {
		t.Fatalf("clear order %v", f.ops)
	}
	if string(f.current) != string(f.stock) {
		t.Fatal("clear did not restore the stock bytes")
	}
}

func TestWhitelistRefusals(t *testing.T) {
	f := newIsland(t)
	w := whitelist{run: f.run(t), dir: t.TempDir()}
	if out := w.work("wl_build", task(map[string]any{"text": "1A-3A", "name": "p15"})); out.Result != contract.ResultVerified {
		t.Fatalf("build %+v", out)
	}
	// Another operator profile is refused.
	f.sbpid = 15
	other := w.run
	w.run = func(ctx context.Context, op, arg string) (string, error) {
		out, err := other(ctx, op, arg)
		return strings.Replace(out, "sbpid=11", "sbpid=15", 1), err
	}
	if out := w.work("wl_deploy", task(map[string]any{"package": "p15"})); out.Result != contract.ResultFailed || !strings.Contains(out.Detail, "profile 11") {
		t.Fatalf("other profile %+v", out)
	}
	w.run = other
	// An install that does not read back as sent fails and leaves the flag alone.
	f.failInstall = true
	if out := w.work("wl_deploy", task(map[string]any{"package": "p15"})); out.Result != contract.ResultFailed || f.flag != "0" {
		t.Fatalf("failed install %+v flag %s", out, f.flag)
	}
	if out := w.work("wl_deploy", task(map[string]any{"package": "../etc"})); out.Result != contract.ResultFailed {
		t.Fatalf("path accepted %+v", out)
	}
	for _, bad := range []string{"wl-install 11 0400", "wl-install 11 05000100" + strings.Repeat("00", 120), "wl-read 70000", "wl-flag 2"} {
		op, arg, _ := strings.Cut(bad, " ")
		if _, err := controlArgs(op, arg); err == nil {
			t.Fatalf("%q accepted", bad)
		}
	}
	if f := capabilities(nil, true, false).(map[string]any)["features"].(map[string]feature)["caWhitelist"]; f.State != "supported" {
		t.Fatalf("caWhitelist %+v", f)
	}
}

func TestLTECheckWithoutListSelectors(t *testing.T) {
	w := whitelist{run: func(_ context.Context, op, arg string) (string, error) {
		if op != "endc-check" || arg != "read" {
			t.Fatalf("unexpected adapter call %s %s", op, arg)
		}
		return "+ESBP: 0\r\nOK", nil
	}}
	result, handled := runChange(&Changes{WL: w}, []string{"plan_whitelist", `{"data":{"native":"endc_enforcement"}}`})
	if !handled || !result.OK {
		t.Fatal(result)
	}
	state := result.Value.(mtkendc.State)
	if state.LTECheck == nil || *state.LTECheck || state.Enabled != nil || state.Entries != nil {
		t.Fatal(state)
	}
	if _, err := (Device{}).Plan(mtkendc.Kind, map[string]any{"lte_check": true, "revision": state.Revision}, nil); err != nil {
		t.Fatal(err)
	}
	if _, err := (Device{}).Plan(mtkendc.Kind, map[string]any{"enabled": true, "revision": state.Revision}, nil); err == nil {
		t.Fatal("unexpected list write")
	}
	if _, err := controlArgs("endc-check", "disable;AT+CFUN=0"); err == nil {
		t.Fatal("untyped input")
	}
}
