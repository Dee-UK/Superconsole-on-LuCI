package cellular

import (
	"context"
	"crypto/sha256"
	"encoding/csv"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"time"

	"modemctl/contract"
	"modemctl/control"
	"modemctl/mc7510/modem"
)

const apnObject = "zwrt_apn_object"

type Device struct {
	M         modem.Writer
	Dir       string
	Pause     func(time.Duration)
	Reachable func() bool
}
type receipt struct {
	Reference       string  `json:"reference"`
	VendorID        string  `json:"vendor_id"`
	Profile         Profile `json:"profile"`
	Prior           string  `json:"prior"`
	PriorManual     string  `json:"prior_manual"`
	RequireInternet bool    `json:"require_internet"`
}
type roamingPolicy struct {
	Allowed bool `json:"allowed"`
}

func text(v any) string {
	if v == nil {
		return ""
	}
	return fmt.Sprint(v)
}
func number(v any) (int, error) { return strconv.Atoi(text(v)) }
func (d Device) pause(t time.Duration) {
	if d.Pause != nil {
		d.Pause(t)
	} else {
		time.Sleep(t)
	}
}
func (d Device) call(method string, args map[string]any) (map[string]any, error) {
	b, _ := json.Marshal(args)
	return d.M.Call(apnObject, method, string(b))
}
func (d Device) change(object, method string, args map[string]any) error {
	b, _ := json.Marshal(args)
	return d.M.Change(object, method, string(b))
}
func (d Device) session() (map[string]any, error) {
	return d.M.Call("zwrt_data", "get_wwaniface", `{"source_module":"WEB","cid":1}`)
}
func connected(s map[string]any) bool {
	return s["connect_status"] == "ipv4_connected" || s["connect_status"] == "ipv4_ipv6_connected" || s["connect_status"] == "ipv6_connected"
}
func rows(v map[string]any) ([]map[string]any, error) {
	a, ok := v["apnListArray"].([]any)
	if !ok {
		return nil, errors.New("APN list unavailable")
	}
	out := []map[string]any{}
	for _, r := range a {
		m, ok := r.(map[string]any)
		if !ok {
			return nil, errors.New("invalid APN row")
		}
		out = append(out, m)
	}
	return out, nil
}
func (d Device) list(method string) ([]map[string]any, error) {
	v, e := d.call(method, map[string]any{})
	if e != nil {
		return nil, e
	}
	return rows(v)
}
func profileMatches(r map[string]any, p Profile) bool {
	return text(r["wanapn"]) == p.APN && text(r["pdpType"]) == p.IPType && text(r["roamingPdpType"]) == p.RoamingType && text(r["pppAuthMode"]) == p.Auth && text(r["username"]) == p.Username && text(r["password"]) == p.Password
}
func reference(p Profile, rev string) string { return "profile/" + p.ID + "/" + rev }
func receiptName(ref string) (string, error) {
	a := strings.Split(ref, "/")
	if len(a) != 3 || a[0] != "profile" || !idPattern.MatchString(a[1]) || !revisionPattern.MatchString(a[2]) {
		return "", errors.New("invalid native profile reference")
	}
	return a[1] + "-" + a[2] + ".json", nil
}
func (d Device) receipt(ref string) (receipt, error) {
	var r receipt
	n, e := receiptName(ref)
	if e != nil {
		return r, e
	}
	e = readFile(filepath.Join(d.Dir, "receipts", n), &r)
	if e == nil && r.Reference != ref {
		e = errors.New("profile receipt identity changed")
	}
	return r, e
}
func (d Device) saveReceipt(r receipt) error {
	path := filepath.Join(d.Dir, "receipts")
	if e := os.Mkdir(path, 0700); e != nil && !os.IsExist(e) {
		return e
	}
	n, e := receiptName(r.Reference)
	if e != nil {
		return e
	}
	return writeFile(filepath.Join(path, n), r)
}
func (d Device) selectedProfile() (string, map[string]any, error) {
	v, e := d.call("get_apn_mode", map[string]any{})
	if e != nil {
		return "", nil, e
	}
	mode, e := number(v["apn_mode"])
	if e != nil || mode < 0 || mode > 1 {
		return "", nil, errors.New("APN selection unavailable")
	}
	if mode == 0 {
		a, e := d.list("get_auto_apn_list")
		if e != nil {
			return "", nil, e
		}
		id := ""
		var selected map[string]any
		for _, r := range a {
			if r["isEnable"] == true {
				if id != "" {
					return "", nil, errors.New("ambiguous automatic APN")
				}
				id = text(r["profileId"])
				selected = r
			}
		}
		if id == "" {
			return "", nil, errors.New("automatic APN unavailable")
		}
		return "auto/" + id, selected, nil
	}
	v, e = d.call("get_enabled_manu_apn_id", map[string]any{})
	if e != nil {
		return "", nil, e
	}
	id := text(v["profileId"])
	a, e := d.list("get_manu_apn_list")
	if e != nil {
		return "", nil, e
	}
	var selected map[string]any
	for _, r := range a {
		if text(r["profileId"]) == id {
			selected = r
		}
	}
	if selected == nil {
		return "", nil, errors.New("selected manual APN unavailable")
	}
	return "manual/" + id, selected, nil
}

func (d Device) selection() (string, error) {
	choice, selected, e := d.selectedProfile()
	if e != nil || strings.HasPrefix(choice, "auto/") {
		return choice, e
	}
	id := strings.TrimPrefix(choice, "manual/")
	entries, e := os.ReadDir(filepath.Join(d.Dir, "receipts"))
	if e != nil && !os.IsNotExist(e) {
		return "", e
	}
	if len(entries) > 64 {
		return "", errors.New("native profile receipts need maintenance")
	}
	for _, entry := range entries {
		var r receipt
		if e := readFile(filepath.Join(d.Dir, "receipts", entry.Name()), &r); e != nil {
			return "", e
		}
		if r.VendorID == id && profileMatches(selected, r.Profile) {
			if _, e := receiptName(r.Reference); e != nil {
				return "", e
			}
			return r.Reference, nil
		}
	}
	return choice, nil
}
func (d Device) State() (control.State, error) {
	choice, e := d.selection()
	if e != nil {
		return nil, e
	}
	s, e := d.session()
	if e != nil {
		return nil, e
	}
	roam, e := number(s["roam_enable"])
	if e != nil || (roam != 0 && roam != 1) {
		return nil, errors.New("roaming permission unavailable")
	}
	policy := roamingPolicy{}
	prefix := "inherit/"
	if e := readFile(filepath.Join(d.Dir, "roaming.json"), &policy); e == nil {
		if policy.Allowed == (roam == 1) {
			prefix = "owned/"
		} else {
			prefix = "observed/"
		}
	} else if !os.IsNotExist(e) {
		return nil, e
	}
	rev := "absent-v1"
	l, e := loadLibrary(d.Dir)
	if e == nil {
		rev = l.Revision
	} else if !os.IsNotExist(e) {
		return nil, e
	}
	return control.State{APNKey: choice, RoamingKey: prefix + strconv.Itoa(roam), RevisionKey: rev}, nil
}
func (d Device) Plan(kind string, data map[string]any, state control.State) (control.Operation, error) {
	op := control.Operation{Kind: kind, Polls: 12, Interval: 2 * time.Second, Unproven: control.Restore, RestoreInterrupted: true, Guard: 6 * time.Minute}
	switch kind {
	case "cellular_restore":
		if len(data) != 0 {
			return op, control.Refusal{Code: "invalid_request", Message: "Restore takes no profile edits."}
		}
		r, e := d.receipt(state[APNKey])
		if e != nil || r.Prior == "" || r.Prior == state[APNKey] {
			return op, control.Refusal{Code: "no_change", Message: "No previous APN selection is available."}
		}
		op.Disrupts = true
		op.Settle = 100 * time.Second
		op.Summary = []string{"Restore the APN selection used before this profile.", "Cellular data will reconnect."}
		op.Changes = []contract.Change{{Key: APNKey, From: state[APNKey], To: r.Prior}}
		return op, nil
	case "cellular_apn":
		id, ok := data["profile_id"].(string)
		rev, rok := data["revision"].(string)
		if !ok || !rok || len(data) != 2 {
			return op, control.Refusal{Code: "invalid_request", Message: "Choose one saved APN profile and refresh its revision."}
		}
		l, e := loadLibrary(d.Dir)
		if e != nil || l.Revision != rev {
			return op, control.Refusal{Code: "stale_plan", Message: "Saved profiles changed; reload before activating."}
		}
		for _, p := range l.Profiles {
			if p.ID == id {
				if state[APNKey] == "" {
					break
				}
				op.Disrupts = true
				op.Settle = 100 * time.Second
				op.Summary = []string{"Activate " + p.Name + " (APN " + p.APN + ").", "Cellular data will reconnect; failed verification restores the previous selection."}
				op.Changes = []contract.Change{{Key: APNKey, From: state[APNKey], To: reference(p, rev)}}
				return op, nil
			}
		}
		return op, control.Refusal{Code: "invalid_request", Message: "Saved APN profile unavailable."}
	case "roaming":
		allowed, ok := data["allowed"].(bool)
		if !ok || len(data) != 1 || state[RoamingKey] == "" {
			return op, control.Refusal{Code: "invalid_request", Message: "Choose whether data roaming is allowed."}
		}
		v := "0"
		label := "Block"
		if allowed {
			v = "1"
			label = "Allow"
		}
		op.Summary = []string{label + " data roaming.", "Blocking roaming may disconnect data while abroad."}
		op.Changes = []contract.Change{{Key: RoamingKey, From: state[RoamingKey], To: "owned/" + v}}
		if state[RoamingKey] == "owned/"+v {
			return op, control.Refusal{Code: "no_change", Message: "This roaming policy is already applied."}
		}
		return op, nil
	}
	return op, control.Refusal{Code: "unsupported_change", Message: "Cellular change unavailable."}
}
func (d Device) Write(key, value string) error {
	if err := privateDir(filepath.Dir(d.Dir)); err != nil {
		return err
	}
	if err := os.Mkdir(d.Dir, 0700); err != nil && !os.IsExist(err) {
		return err
	}
	release, e := take(d.Dir)
	if e != nil {
		return e
	}
	defer release()
	switch key {
	case RoamingKey:
		return d.setRoaming(value)
	case APNKey:
		return d.setAPN(value)
	}
	return fmt.Errorf("%w: unsupported cellular setting", control.ErrRefused)
}
func (d Device) setRoaming(value string) error {
	p := strings.Split(value, "/")
	if len(p) != 2 || (p[0] != "owned" && p[0] != "inherit") || (p[1] != "0" && p[1] != "1") {
		return fmt.Errorf("%w: invalid roaming policy", control.ErrRefused)
	}
	flag := 0
	if p[1] == "1" {
		flag = 1
	}
	sendErr := d.change("zwrt_data", "set_wwaniface", map[string]any{"source_module": "WEB", "cid": 1, "roam_enable": flag})
	s, e := d.session()
	if e != nil || text(s["roam_enable"]) != p[1] {
		if sendErr != nil {
			return sendErr
		}
		return errors.New("roaming permission did not match")
	}
	if p[0] == "inherit" {
		e = os.Remove(filepath.Join(d.Dir, "roaming.json"))
		if os.IsNotExist(e) {
			e = nil
		}
		return e
	}
	return writeFile(filepath.Join(d.Dir, "roaming.json"), roamingPolicy{Allowed: flag == 1})
}
func (d Device) waitSession(up bool, seconds int) error {
	for i := 0; i < seconds; i++ {
		s, e := d.session()
		if e == nil && connected(s) == up {
			return nil
		}
		d.pause(time.Second)
	}
	return errors.New("cellular session did not reach the requested state")
}
func (d Device) selectExisting(value string) error {
	parts := strings.Split(value, "/")
	if len(parts) != 2 || (parts[0] != "auto" && parts[0] != "manual") || !idPattern.MatchString(parts[1]) {
		return fmt.Errorf("%w: invalid previous APN selection", control.ErrRefused)
	}
	mode := 0
	method := "get_auto_apn_list"
	if parts[0] == "manual" {
		mode = 1
		method = "get_manu_apn_list"
	}
	a, e := d.list(method)
	if e != nil {
		return e
	}
	found := false
	for _, r := range a {
		found = found || text(r["profileId"]) == parts[1]
	}
	if !found {
		return errors.New("previous APN no longer exists")
	}
	oldChoice, _ := d.selection()
	priorManual := ""
	if old, e := d.receipt(oldChoice); e == nil {
		priorManual = old.PriorManual
	}
	if e = d.disconnect(); e != nil {
		return e
	}
	_ = d.change(apnObject, "set_apn_mode", map[string]any{"apn_mode": mode})
	if mode == 0 && priorManual != "" {
		_ = d.change(apnObject, "enable_manu_apn_id", map[string]any{"profileId": priorManual})
	}
	if mode == 1 {
		_ = d.change(apnObject, "enable_manu_apn_id", map[string]any{"profileId": parts[1]})
	}
	// Automatic selection belongs to the provider. Switching back to auto must
	// not activate/rewrite an automatic record; verify its selected ID instead.
	s, e := d.selection()
	if e != nil || s != value {
		return errors.New("APN selection did not match")
	}
	// Provider selectors can reconnect before all selection writes finish.
	// End that bearer so reconnect establishes the final selected context.
	return d.disconnect()
}
func (d Device) reconnect() error {
	s, e := d.session()
	if e != nil {
		return e
	}
	if connected(s) {
		return nil
	}
	sendErr := d.change("zwrt_data", "set_wwaniface", map[string]any{"source_module": "WEB", "cid": 1, "enable": 1})
	if e = d.waitSession(true, 15); e == nil {
		return nil
	}
	if sendErr != nil {
		return sendErr
	}
	return e
}
func (d Device) setAPN(value string) error {
	if !strings.HasPrefix(value, "profile/") {
		if e := d.selectExisting(value); e != nil {
			return e
		}
		return d.reconnect()
	}
	if r, e := d.receipt(value); e == nil {
		a, e := d.list("get_manu_apn_list")
		if e != nil {
			return e
		}
		for _, row := range a {
			if text(row["profileId"]) == r.VendorID && profileMatches(row, r.Profile) {
				if e = d.disconnect(); e != nil {
					return e
				}
				if e = d.selectVendor(r.VendorID); e != nil {
					return e
				}
				return d.reconnect()
			}
		}
		return errors.New("native profile's modem record changed")
	} else if !os.IsNotExist(e) {
		return e
	}
	parts := strings.Split(value, "/")
	if _, e := receiptName(value); e != nil {
		return e
	}
	l, e := loadLibrary(d.Dir)
	if e != nil || l.Revision != parts[2] {
		return fmt.Errorf("%w: native profile changed", control.ErrRefused)
	}
	var profile *Profile
	for _, p := range l.Profiles {
		if p.ID == parts[1] {
			copy := p
			profile = &copy
		}
	}
	if profile == nil {
		return fmt.Errorf("%w: native profile missing", control.ErrRefused)
	}
	prior, e := d.selection()
	if e != nil {
		return e
	}
	before, e := d.list("get_manu_apn_list")
	if e != nil {
		return e
	}
	ids := map[string]bool{}
	for _, r := range before {
		ids[text(r["profileId"])] = true
	}
	nameHash := sha256.Sum256([]byte(value))
	name := fmt.Sprintf("SC-%x", nameHash[:12])
	previousManual, e := d.call("get_enabled_manu_apn_id", map[string]any{})
	if e != nil {
		return e
	}
	r := receipt{Reference: value, Profile: *profile, Prior: prior, RequireInternet: d.reachable(), PriorManual: text(previousManual["profileId"])}
	if e = writeFile(filepath.Join(d.Dir, "transition.json"), r); e != nil {
		return e
	}
	ip, _ := strconv.Atoi(profile.IPType)
	roam, _ := strconv.Atoi(profile.RoamingType)
	auth, _ := strconv.Atoi(profile.Auth)
	_ = d.change(apnObject, "add_manu_apn", map[string]any{"profilename": name, "wanapn": profile.APN, "username": profile.Username, "password": profile.Password, "pdpType": ip, "roamingPdpType": roam, "pppAuthMode": auth})
	after, e := d.list("get_manu_apn_list")
	if e != nil {
		return e
	}
	var added map[string]any
	for _, row := range after {
		if !ids[text(row["profileId"])] {
			if added != nil || text(row["profilename"]) != name {
				return errors.New("new APN identity is ambiguous")
			}
			added = row
		}
	}
	if added == nil {
		return errors.New("new APN was not observed")
	}
	r.VendorID = text(added["profileId"])
	// Readback is authoritative, including providers which silently normalize fields.
	if !profileMatches(added, *profile) {
		_ = d.change(apnObject, "delete_manu_apn", map[string]any{"profileId": r.VendorID})
		return fmt.Errorf("%w: modem did not preserve every requested APN field", control.ErrRefused)
	}
	if e = d.saveReceipt(r); e != nil {
		return e
	}
	if e = writeFile(filepath.Join(d.Dir, "transition.json"), r); e != nil {
		return e
	}
	if e = d.disconnect(); e != nil {
		return e
	}
	if e = d.selectVendor(r.VendorID); e != nil {
		return e
	}
	return d.reconnect()
}
func (d Device) selectVendor(id string) error {
	_ = d.change(apnObject, "set_apn_mode", map[string]any{"apn_mode": 1})
	_ = d.change(apnObject, "enable_manu_apn_id", map[string]any{"profileId": id})
	v, e := d.call("get_apn_mode", map[string]any{})
	if e != nil || text(v["apn_mode"]) != "1" {
		return errors.New("manual selection did not match")
	}
	v, e = d.call("get_enabled_manu_apn_id", map[string]any{})
	if e != nil || text(v["profileId"]) != id {
		return errors.New("selected APN did not match")
	}
	return d.disconnect()
}

var networkSuffix = regexp.MustCompile(`^\.mnc[0-9]{3}\.mcc[0-9]{3}\.gprs$`)

func (d Device) reachable() bool {
	if d.Reachable != nil {
		return d.Reachable()
	}
	ctx, cancel := context.WithTimeout(context.Background(), 4*time.Second)
	defer cancel()
	return exec.CommandContext(ctx, "/bin/ping", "-c", "1", "-W", "2", "1.1.1.1").Run() == nil
}
func (d Device) disconnect() error {
	s, e := d.session()
	if e != nil {
		return e
	}
	if !connected(s) {
		return nil
	}
	sendErr := d.change("zwrt_data", "set_wwaniface", map[string]any{"source_module": "WEB", "cid": 1, "enable": 0})
	if e = d.waitSession(false, 20); e == nil {
		return nil
	}
	if sendErr != nil {
		return sendErr
	}
	return e
}

// contextReports keeps only a complete, unambiguous radio CID report. Provider
// get_apn_at_cid may retain CID0 after the actual data context moves to CID2.
func contextReports(raw, prefix string) (map[int][]string, bool) {
	out := map[int][]string{}
	for _, line := range strings.Split(strings.ReplaceAll(raw, "\r", ""), "\n") {
		line = strings.TrimSpace(line)
		if !strings.HasPrefix(line, prefix) {
			continue
		}
		reader := csv.NewReader(strings.NewReader(strings.TrimSpace(strings.TrimPrefix(line, prefix))))
		reader.TrimLeadingSpace = true
		f, e := reader.Read()
		if e != nil || len(f) < 3 {
			return nil, false
		}
		cid, e := strconv.Atoi(f[0])
		if e != nil || cid < 0 || cid > 31 {
			return nil, false
		}
		if old, ok := out[cid]; ok && (old[1] != f[1] || old[2] != f[2]) {
			return nil, false
		}
		out[cid] = f
	}
	return out, len(out) > 0
}
func networkAPNMatches(actual, expected string) bool {
	return actual == expected || expected == "" && actual != "" || strings.HasPrefix(actual, expected) && networkSuffix.MatchString(strings.TrimPrefix(actual, expected))
}
func matchingActiveContext(definitions, active string, expected Profile) (string, bool) {
	defined, ok := contextReports(definitions, "+CGDCONT:")
	if !ok {
		return "", false
	}
	reports, ok := contextReports(active, "+CGCONTRDP:")
	if !ok {
		return "", false
	}
	protocol := map[string]string{"1": "IP", "2": "IPV6", "3": "IPV4V6"}[expected.IPType]
	var apn string
	found := false
	for cid, f := range defined {
		if f[2] != expected.APN || strings.ToUpper(f[1]) != protocol {
			continue
		}
		if r, ok := reports[cid]; ok && networkAPNMatches(r[2], expected.APN) {
			// A stale provider index cannot resolve two matching active contexts safely.
			if found {
				return "", false
			}
			apn = r[2]
			found = true
		}
	}
	return apn, found
}

func uniqueActiveContext(definitions, active string, expected Profile) bool {
	_, unique := matchingActiveContext(definitions, active, expected)
	return unique
}
func (d Device) Proves(c contract.Change) (bool, error) {
	s, e := d.State()
	if e != nil {
		return false, e
	}
	if s[c.Key] != c.To {
		return false, nil
	}
	if c.Key != APNKey {
		return true, nil
	}
	var expected Profile
	internet := false
	if strings.HasPrefix(c.To, "profile/") {
		r, e := d.receipt(c.To)
		if e != nil {
			return false, e
		}
		expected = r.Profile
		internet = r.RequireInternet
	} else {
		p := strings.Split(c.To, "/")
		if len(p) != 2 {
			return false, errors.New("APN proof reference unavailable")
		}
		method := "get_manu_apn_list"
		if p[0] == "auto" {
			method = "get_auto_apn_list"
		}
		a, e := d.list(method)
		if e != nil {
			return false, e
		}
		found := false
		for _, r := range a {
			if text(r["profileId"]) == p[1] {
				expected.APN = text(r["wanapn"])
				expected.IPType = text(r["pdpType"])
				found = true
			}
		}
		if !found {
			return false, errors.New("APN proof profile unavailable")
		}
	}
	definitions, e := d.M.Read("AT+CGDCONT?")
	if e != nil {
		return false, e
	}
	active, e := d.M.Read("AT+CGCONTRDP")
	if e != nil {
		return false, e
	}
	if !uniqueActiveContext(definitions, active, expected) {
		return false, nil
	}
	if internet && !d.reachable() {
		return false, nil
	}
	return true, nil
}

// Summary exposes selection and permission, never stored profile credentials.
func (d Device) Summary() (map[string]any, error) {
	s, e := d.State()
	if e != nil {
		return nil, e
	}
	parts := strings.Split(s[APNKey], "/")
	nativeID := ""
	restore := false
	if len(parts) == 3 && parts[0] == "profile" {
		nativeID = parts[1]
		r, e := d.receipt(s[APNKey])
		restore = e == nil && r.Prior != "" && r.Prior != s[APNKey]
	}
	p := strings.Split(s[RoamingKey], "/")
	activeName, activeAPN, activeRevision := "", "", ""
	if r, e := d.receipt(s[APNKey]); e == nil {
		activeName = r.Profile.Name
		activeAPN = r.Profile.APN
		activeRevision = strings.Split(r.Reference, "/")[2]
	}
	return map[string]any{"active_name": activeName, "active_apn": activeAPN, "active_revision": activeRevision, "selection": s[APNKey], "profile_id": nativeID, "profiles_revision": s[RevisionKey], "roaming_allowed": p[1] == "1", "roaming_owned": p[0] == "owned", "restore_available": restore}, nil
}

// SavedRoaming is used only by the privileged service reconciler, never a reader.
func (d Device) SavedRoaming() (bool, bool, error) {
	var p roamingPolicy
	e := readFile(filepath.Join(d.Dir, "roaming.json"), &p)
	if os.IsNotExist(e) {
		return false, false, nil
	}
	return p.Allowed, e == nil, e
}
