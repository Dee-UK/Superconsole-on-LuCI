package cellular

import (
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"syscall"
	"testing"
	"time"

	"modemctl/contract"
	"modemctl/control"
)

// Only the external hardware boundary is simulated. The library, receipt store,
// native planner, radio journal/apply/readback/rollback and persistence are real.
type hardware struct {
	mode             int
	selected         string
	manual           []map[string]any
	auto             map[string]any
	up               bool
	roaming          int
	contextAPN       string
	contextIP        string
	activeAPN        string
	normalize        bool
	lostReply        bool
	stuckPolicy      bool
	wrongContext     bool
	earlyConnect     bool
	radioCID         int
	moveCIDOnRestore bool
	ambiguousData    bool
	sequence         []string
}

func clone(v map[string]any) map[string]any {
	b, _ := json.Marshal(v)
	var out map[string]any
	json.Unmarshal(b, &out)
	return out
}
func (h *hardware) selectedRow() map[string]any {
	if h.mode == 0 {
		return h.auto
	}
	for _, r := range h.manual {
		if r["profileId"] == h.selected {
			return r
		}
	}
	return nil
}
func (h *hardware) Call(o, m string, _ ...string) (map[string]any, error) {
	switch o + "." + m {
	case "zwrt_apn_object.get_apn_mode":
		return map[string]any{"apn_mode": h.mode}, nil
	case "zwrt_apn_object.get_enabled_manu_apn_id":
		return map[string]any{"profileId": h.selected}, nil
	case "zwrt_apn_object.get_manu_apn_list":
		a := []any{}
		for _, r := range h.manual {
			a = append(a, clone(r))
		}
		return map[string]any{"apnListArray": a}, nil
	case "zwrt_apn_object.get_auto_apn_list":
		return map[string]any{"apnListArray": []any{clone(h.auto)}}, nil
	case "zwrt_apn_object.get_apn_at_cid":
		return map[string]any{"cid": 0, "wanapn": h.contextAPN}, nil
	case "zwrt_data.get_wwaniface":
		s := "disconnected"
		if h.up {
			s = "ipv4_connected"
		}
		return map[string]any{"cid": 1, "connect_status": s, "roam_enable": h.roaming}, nil
	}
	return nil, errors.New("unimplemented hardware read")
}
func (h *hardware) Change(o, m, args string) error {
	var q map[string]any
	if e := json.Unmarshal([]byte(args), &q); e != nil {
		return e
	}
	h.sequence = append(h.sequence, o+"."+m)
	switch o + "." + m {
	case "zwrt_apn_object.add_manu_apn":
		r := clone(q)
		r["profileId"] = fmt.Sprintf("manu%d", len(h.manual)+1)
		r["isEnable"] = false
		if h.normalize {
			r["roamingPdpType"] = 3
		}
		h.manual = append(h.manual, r)
	case "zwrt_apn_object.delete_manu_apn":
		for i, r := range h.manual {
			if r["profileId"] == q["profileId"] {
				h.manual = append(h.manual[:i], h.manual[i+1:]...)
				break
			}
		}
	case "zwrt_apn_object.set_apn_mode":
		h.mode = int(q["apn_mode"].(float64))
		if h.moveCIDOnRestore && h.mode == 0 {
			h.radioCID = 2
		}
		if h.earlyConnect {
			// A vendor selector may bring data back before the remaining profile
			// writes. That bearer still uses the previous radio context.
			h.up = true
		}
	case "zwrt_apn_object.enable_manu_apn_id":
		h.selected = q["profileId"].(string)
	case "zwrt_apn_object.enableAutoApnid":
		if q["profileId"] != h.auto["profileId"] {
			return errors.New("wrong auto identity")
		}
	case "zwrt_data.set_wwaniface":
		if v, ok := q["roam_enable"]; ok && !h.stuckPolicy {
			h.roaming = int(v.(float64))
		}
		if v, ok := q["enable"]; ok {
			h.up = v.(float64) == 1
			if h.up {
				r := h.selectedRow()
				h.contextAPN = text(r["wanapn"])
				h.contextIP = text(r["pdpType"])
				h.activeAPN = h.contextAPN
			}
		}
	default:
		return errors.New("unimplemented hardware write")
	}
	if h.lostReply {
		return errors.New("ubus status 9 after effect")
	}
	return nil
}
func (h *hardware) Read(cmd string) (string, error) {
	ip := map[string]string{"1": "IP", "2": "IPV6", "3": "IPV4V6"}[h.contextIP]
	switch cmd {
	case "AT+CGDCONT?":
		out := fmt.Sprintf("+CGDCONT: %d,%q,%q,\"\"\r\n", h.radioCID, ip, h.contextAPN)
		if h.ambiguousData && h.mode == 1 {
			out += fmt.Sprintf("+CGDCONT: %d,%q,%q,\"\"\r\n", h.radioCID+3, ip, h.contextAPN)
		}
		return out + "OK\r\n", nil
	case "AT+CGCONTRDP":
		apn := h.activeAPN
		if h.wrongContext && h.mode == 1 {
			apn = "other.example"
		}
		out := fmt.Sprintf("+CGCONTRDP: %d,5,%q,\"\"\r\n", h.radioCID, apn+".mnc001.mcc001.gprs")
		if h.ambiguousData && h.mode == 1 {
			out += fmt.Sprintf("+CGCONTRDP: %d,8,%q,\"\"\r\n", h.radioCID+3, apn+".mnc001.mcc001.gprs")
		}
		return out + "OK\r\n", nil
	}
	return "", errors.New("unimplemented AT read")
}
func (h *hardware) Query(c string) (string, error) { return h.Read(c) }
func (h *hardware) SetLTEBands(string) error       { return errors.New("not used") }
func (h *hardware) Raw(string) (string, error)     { return "", errors.New("not used") }
func (h *hardware) Reselect() error                { return errors.New("not used") }

type boundary struct {
	Device
	h *hardware
}

func (b boundary) Read() (control.State, error) { return b.State() }
func (b boundary) Connected() (bool, error)     { return b.h.up, nil }
func fixture(t *testing.T) (Device, *hardware) {
	t.Helper()
	dir := filepath.Join(t.TempDir(), "cellular")
	os.Chmod(filepath.Dir(dir), 0700)
	os.Mkdir(dir, 0700)
	p := Profile{ID: "p1", Name: "Native", APN: "native.example", IPType: "1", RoamingType: "3", Auth: "1", Username: "account", Password: "disposable-secret"}
	if e := writeFile(filepath.Join(dir, "profiles.json"), library{Schema: 1, Revision: strings.Repeat("a", 32), Profiles: []Profile{p}}); e != nil {
		t.Fatal(e)
	}
	stock := map[string]any{"profileId": "manu1", "profilename": "Stock manual", "wanapn": "stock-manual.example", "pdpType": 1, "roamingPdpType": 3, "pppAuthMode": 0, "username": "", "password": "", "isEnable": true}
	auto := clone(stock)
	auto["profileId"] = "auto1"
	auto["wanapn"] = "original.example"
	h := &hardware{selected: "manu1", manual: []map[string]any{stock}, auto: auto, up: true, roaming: 1, contextAPN: "original.example", activeAPN: "original.example", contextIP: "1"}
	return Device{M: h, Dir: dir, Pause: func(time.Duration) {}, Reachable: func() bool { return true }}, h
}
func run(t *testing.T, d Device, h *hardware, kind string, data map[string]any) *contract.Job {
	t.Helper()
	journal := filepath.Join(t.TempDir(), "journal")
	var id string
	b := boundary{d, h}
	engine := control.Engine{Store: control.Store{Dir: journal, Keep: 16}, Device: b, Plans: func(kind string, data map[string]any, state control.State) (control.Operation, error) {
		op, e := d.Plan(kind, data, state)
		op.Polls = 3
		op.Interval = time.Millisecond
		op.Settle = 10 * time.Millisecond
		return op, e
	}, Tick: time.Nanosecond, Spawn: func(verb, s string, _ *os.File) error {
		if verb == "job" {
			id = s
		}
		return nil
	}}
	plan, e := engine.Plan(kind, data)
	if e != nil {
		t.Fatal(e)
	}
	encoded, _ := json.Marshal(plan)
	if strings.Contains(string(encoded), "disposable-secret") {
		t.Fatal("secret in public plan")
	}
	if _, e = engine.Submit(kind, data, plan.StateHash); e != nil {
		t.Fatal(e)
	}
	f, e := os.OpenFile(filepath.Join(journal, "operation.lock"), os.O_RDWR, 0600)
	if e != nil {
		t.Fatal(e)
	}
	if e = syscall.Flock(int(f.Fd()), syscall.LOCK_EX|syscall.LOCK_NB); e != nil {
		t.Fatal(e)
	}
	if e = engine.Run(id, f); e != nil {
		t.Fatal(e)
	}
	job, e := engine.Latest()
	if e != nil {
		t.Fatal(e)
	}
	return job
}
func TestNativeActivationAndRestoreUseSharedStateAndActualContext(t *testing.T) {
	d, h := fixture(t)
	stock := clone(h.manual[0])
	h.lostReply = true
	job := run(t, d, h, "cellular_apn", map[string]any{"profile_id": "p1", "revision": strings.Repeat("a", 32)})
	if !job.Done || job.Result.Result != contract.ResultVerified || job.Result.Recovery != "verified" || h.activeAPN != "native.example" {
		t.Fatalf("activation: %+v result=%+v", job, job.Result)
	}
	if len(h.manual) != 2 || fmt.Sprint(h.manual[0]) != fmt.Sprint(stock) {
		t.Fatal("stock APN changed")
	}
	// A fresh adapter process reads the same persisted receipt/library and hardware.
	restarted := d
	s, e := restarted.Summary()
	if e != nil || s["profile_id"] != "p1" || s["restore_available"] != true {
		t.Fatal(s, e)
	}
	job = run(t, restarted, h, "cellular_restore", map[string]any{})
	if job.Result.Result != contract.ResultVerified || h.mode != 0 || h.activeAPN != "original.example" || h.selected != "manu1" {
		t.Fatalf("restore %+v mode=%d apn=%s", job, h.mode, h.activeAPN)
	}
}
func TestNormalizedProtocolIsRefusedBeforeDisconnect(t *testing.T) {
	d, h := fixture(t)
	l, _ := loadLibrary(d.Dir)
	l.Profiles[0].RoamingType = "2"
	writeFile(filepath.Join(d.Dir, "profiles.json"), l)
	h.normalize = true
	job := run(t, d, h, "cellular_apn", map[string]any{"profile_id": "p1", "revision": l.Revision})
	if job.Result.Result != contract.ResultFailed || h.mode != 0 || !h.up || len(h.manual) != 1 {
		t.Fatalf("normalized setting accepted: %+v", job)
	}
	for _, op := range h.sequence {
		if op == "zwrt_data.set_wwaniface" {
			t.Fatal("disconnected before full profile readback")
		}
	}
}
func TestRoamingPermissionAndPrivatePolicyRecoverFromLostReply(t *testing.T) {
	d, h := fixture(t)
	h.lostReply = true
	job := run(t, d, h, "roaming", map[string]any{"allowed": false})
	if job.Result.Result != contract.ResultVerified || h.roaming != 0 || !h.up {
		t.Fatalf("job=%+v result=%+v", job, job.Result)
	}
	d2 := d
	s, e := d2.Summary()
	if e != nil || s["roaming_allowed"] != false || s["roaming_owned"] != true {
		t.Fatal(s, e)
	}
	allowed, exists, e := d2.SavedRoaming()
	if e != nil || !exists || allowed {
		t.Fatal(allowed, exists, e)
	}
	job = run(t, d2, h, "roaming", map[string]any{"allowed": true})
	if job.Result.Result != contract.ResultVerified || h.roaming != 1 {
		t.Fatalf("job=%+v result=%+v", job, job.Result)
	}
}
func TestActiveAPNProofRequiresRadioContextAndWorkingBaselineInternet(t *testing.T) {
	d, h := fixture(t)
	l, _ := loadLibrary(d.Dir)
	s, _ := d.State()
	op, e := d.Plan("cellular_apn", map[string]any{"profile_id": "p1", "revision": l.Revision}, s)
	if e != nil {
		t.Fatal(e)
	}
	c := op.Changes[0]
	if e = d.Write(c.Key, c.To); e != nil {
		t.Fatal(e)
	}
	h.wrongContext = true
	if ok, _ := d.Proves(c); ok {
		t.Fatal("wrong network APN accepted")
	}
	h.wrongContext = false
	d.Reachable = func() bool { return false }
	if ok, _ := d.Proves(c); ok {
		t.Fatal("lost baseline Internet accepted")
	}
}
func TestStaleLibraryAndConcurrentProfileEditRefused(t *testing.T) {
	d, h := fixture(t)
	s, _ := d.State()
	if _, e := d.Plan("cellular_apn", map[string]any{"profile_id": "p1", "revision": strings.Repeat("b", 32)}, s); e == nil {
		t.Fatal("stale revision")
	}
	release, e := take(d.Dir)
	if e != nil {
		t.Fatal(e)
	}
	defer release()
	if e = d.Write(RoamingKey, "owned/0"); e == nil || h.roaming != 1 {
		t.Fatal("concurrent writer reached modem")
	}
}

func TestWrongActiveAPNAutomaticallyRestoresPreviousSelection(t *testing.T) {
	d, h := fixture(t)
	h.wrongContext = true
	job := run(t, d, h, "cellular_apn", map[string]any{"profile_id": "p1", "revision": strings.Repeat("a", 32)})
	if job.Result.Result != contract.ResultFailed || !job.Result.Restored || job.Result.Recovery != "verified" || h.mode != 0 || h.activeAPN != "original.example" {
		t.Fatalf("job=%+v result=%+v mode=%d apn=%s", job, job.Result, h.mode, h.activeAPN)
	}
}
func TestInterruptedHalfAppliedPolicyRollsBackDespiteConnectedData(t *testing.T) {
	d, h := fixture(t)
	prior, _ := d.State()
	op, e := d.Plan("roaming", map[string]any{"allowed": false}, prior)
	if e != nil {
		t.Fatal(e)
	}
	op.Polls = 2
	op.Interval = time.Millisecond
	// The modem acted before private policy persistence. Data is still connected;
	// connection health alone must not accept this incomplete transaction.
	h.roaming = 0
	journal := t.TempDir()
	id := "20260101T000000.000000001-00000001"
	entry := control.Entry{Schema: 1, ID: id, Operation: op, Prior: prior, Phase: "writing", State: contract.JobRunning, StartedAt: 1}
	raw, _ := json.Marshal(entry)
	os.WriteFile(filepath.Join(journal, id+".json"), raw, 0600)
	engine := control.Engine{Store: control.Store{Dir: journal, Keep: 8}, Device: boundary{d, h}, Plans: d.Plan, Tick: time.Nanosecond}
	job, e := engine.Latest()
	if e != nil || job == nil || !job.Done || !job.Result.Restored || h.roaming != 1 || !h.up {
		t.Fatalf("interrupted job=%+v err=%v roaming=%d", job, e, h.roaming)
	}
	if _, e := os.Stat(filepath.Join(d.Dir, "roaming.json")); !os.IsNotExist(e) {
		t.Fatal("inherited policy was not restored")
	}
}
func TestSavedProfileEditDoesNotRewriteActiveReceipt(t *testing.T) {
	d, h := fixture(t)
	job := run(t, d, h, "cellular_apn", map[string]any{"profile_id": "p1", "revision": strings.Repeat("a", 32)})
	if job.Result.Result != contract.ResultVerified {
		t.Fatal(job.Result)
	}
	l, _ := loadLibrary(d.Dir)
	l.Revision = strings.Repeat("b", 32)
	l.Profiles[0].APN = "edited.example"
	l.Profiles[0].Name = "Edited saved profile"
	writeFile(filepath.Join(d.Dir, "profiles.json"), l)
	summary, e := d.Summary()
	if e != nil || summary["active_apn"] != "native.example" || summary["active_name"] != "Native" || summary["active_revision"] != strings.Repeat("a", 32) || summary["profiles_revision"] != l.Revision {
		t.Fatal(summary, e)
	}
}

func TestLossOfPreviouslyWorkingInternetRestoresAutomaticAPN(t *testing.T) {
	d, h := fixture(t)
	d.Reachable = func() bool { return h.mode == 0 }
	job := run(t, d, h, "cellular_apn", map[string]any{"profile_id": "p1", "revision": strings.Repeat("a", 32)})
	if job.Result.Result != contract.ResultFailed || !job.Result.Restored || h.activeAPN != "original.example" || !h.up {
		t.Fatalf("job=%+v result=%+v", job, job.Result)
	}
}
func TestInterruptedStoredTargetStillRequiresActualSessionProof(t *testing.T) {
	d, h := fixture(t)
	prior, _ := d.State()
	op, e := d.Plan("cellular_apn", map[string]any{"profile_id": "p1", "revision": strings.Repeat("a", 32)}, prior)
	if e != nil {
		t.Fatal(e)
	}
	op.Polls = 2
	op.Interval = time.Millisecond
	op.Settle = 10 * time.Millisecond
	if e = d.Write(APNKey, op.Changes[0].To); e != nil {
		t.Fatal(e)
	}
	h.wrongContext = true
	journal := t.TempDir()
	id := "20260101T000000.000000001-00000002"
	entry := control.Entry{Schema: 1, ID: id, Operation: op, Prior: prior, Phase: "writing", State: contract.JobRunning, StartedAt: 1}
	raw, _ := json.Marshal(entry)
	os.WriteFile(filepath.Join(journal, id+".json"), raw, 0600)
	engine := control.Engine{Store: control.Store{Dir: journal, Keep: 8}, Device: boundary{d, h}, Plans: d.Plan, Tick: time.Nanosecond}
	job, e := engine.Latest()
	if e != nil || job == nil || !job.Done || job.Result.Result == contract.ResultVerified || !job.Result.Restored || h.mode != 0 || h.activeAPN != "original.example" {
		t.Fatalf("job=%+v error=%v mode=%d", job, e, h.mode)
	}
}

func TestVendorSelectionMayReconnectBeforeProfileTransactionFinishes(t *testing.T) {
	d, h := fixture(t)
	h.earlyConnect = true
	job := run(t, d, h, "cellular_apn", map[string]any{"profile_id": "p1", "revision": strings.Repeat("a", 32)})
	if job.Result.Result != contract.ResultVerified || h.activeAPN != "native.example" {
		t.Fatalf("early bearer accepted without final profile effect: %+v", job.Result)
	}
	job = run(t, d, h, "cellular_restore", map[string]any{})
	if job.Result.Result != contract.ResultVerified || h.activeAPN != "original.example" || h.selected != "manu1" {
		t.Fatalf("restore after autonomous reconnect: %+v", job.Result)
	}
}

func TestRestoreUsesActualDataContextWhenProviderMappingIsStale(t *testing.T) {
	d, h := fixture(t)
	h.moveCIDOnRestore = true
	job := run(t, d, h, "cellular_apn", map[string]any{"profile_id": "p1", "revision": strings.Repeat("a", 32)})
	if job.Result.Result != contract.ResultVerified {
		t.Fatalf("activation: %+v", job.Result)
	}
	job = run(t, d, h, "cellular_restore", map[string]any{})
	if job.Result.Result != contract.ResultVerified || h.radioCID != 2 || h.mode != 0 {
		t.Fatalf("restore CID moved while provider mapping stays0: %+v", job.Result)
	}
}
func TestAmbiguousMatchingActiveDataContextsAreNotAccepted(t *testing.T) {
	d, h := fixture(t)
	h.ambiguousData = true
	job := run(t, d, h, "cellular_apn", map[string]any{"profile_id": "p1", "revision": strings.Repeat("a", 32)})
	if job.Result.Result != contract.ResultFailed || !job.Result.Restored || h.mode != 0 || h.activeAPN != "original.example" {
		t.Fatalf("ambiguous radio contexts accepted: %+v", job.Result)
	}
}
