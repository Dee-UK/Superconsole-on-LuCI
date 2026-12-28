package whitelist

import (
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"modemctl/contract"
	"modemctl/control"
)

const firmware = "BD_LIVUKMC7510V1.0.0B05" // fixture identity, not a supported-build gate

// fake is the modem for one profile. raw records writes in order.
type fake struct {
	sbpid    int
	feature  bool
	combos   []string
	firmware string
	raw      []string
	refuse   bool
}

func (f *fake) Call(object, method string, _ ...string) (map[string]any, error) {
	if method == "get_zwrt_common_info" {
		return map[string]any{"wa_inner_version": f.firmware}, nil
	}
	return nil, errors.New("no")
}

func (f *fake) Read(c string) (string, error) {
	switch c {
	case "AT+ESBP?":
		return "+ESBP: 0," + itoa(f.sbpid) + ",\"x\"\r\nOK\r\n", nil
	case query909:
		if f.feature {
			return "+ESBP: 1\r\nOK\r\n", nil
		}
		return "+ESBP: 0\r\nOK\r\n", nil
	case "AT+ECASW?":
		return "+ECASW: 1\r\nOK\r\n", nil
	case "AT+ECACOMB=0,0":
		return "+ECACOMB: \"" + strings.Join(f.combos, ";") + "\"\r\nOK\r\n", nil
	}
	return "", errors.New("no")
}

func itoa(n int) string {
	if n == 0 {
		return "0"
	}
	s := ""
	for ; n > 0; n /= 10 {
		s = string(rune('0'+n%10)) + s
	}
	return s
}

func (f *fake) Query(string) (string, error)        { return "", errors.New("no") }
func (f *fake) Change(string, string, string) error { return errors.New("no") }
func (f *fake) Reselect() error                     { return errors.New("no") }
func (f *fake) SetLTEBands(string) error            { return errors.New("no") }
func (f *fake) Raw(c string) (string, error) {
	f.raw = append(f.raw, c)
	if f.refuse {
		return "ERROR\r\n", errors.New("refused")
	}
	f.feature = strings.HasSuffix(c, ",1")
	return "OK\r\n", nil
}

func fixture(t *testing.T, name string) []byte {
	t.Helper()
	raw, err := os.ReadFile("../../drivers/mc7510/testdata/" + name)
	if err != nil {
		t.Skip("capture not present; run scripts/restore-mc7510-fixtures.py")
	}
	return raw
}

func rig(t *testing.T) (*fake, Store) {
	t.Helper()
	dir := t.TempDir()
	root := filepath.Join(dir, "vendor")
	os.MkdirAll(filepath.Join(root, "mdota2", "mtk_default"), 0o755)
	os.MkdirAll(filepath.Join(root, "nvdata", "md", "NVRAM", "NVD_DATA"), 0o755)
	f := &fake{sbpid: 11, firmware: firmware}
	boot := filepath.Join(dir, "boot-id")
	os.WriteFile(boot, []byte("boot-before"), 0o600)
	s := Store{M: f, Root: root, Dir: filepath.Join(dir, "data"), Boot: boot}
	os.WriteFile(s.path(12), fixture(t, "p35-stock-sbpid12.mcfopota"), 0o644)
	os.WriteFile(s.lteh(), make([]byte, 8308), 0o644)
	return f, s
}

func task(data map[string]any) control.Task {
	return control.Task{Data: data, Progress: func(string) {}}
}

const combos = "1A-3A\n1A-3A-7A"

func built(t *testing.T, s Store) string {
	t.Helper()
	if out := s.Build(task(map[string]any{"text": combos, "strict": true, "name": "test"})); out.Result != contract.ResultVerified {
		t.Fatalf("%+v", out)
	}
	return "test.mcfopota"
}

func TestAPackageIsBuiltValidatedAndListed(t *testing.T) {
	_, s := rig(t)
	name := built(t, s)
	list := s.Packages()["packages"]
	if !strings.Contains(strings.ToLower(jsonOf(t, list)), name) {
		t.Fatal(jsonOf(t, list))
	}
}

func TestPreviewChangesNothing(t *testing.T) {
	f, s := rig(t)
	name := built(t, s)
	if out := s.Preview(task(map[string]any{"package": name})); out.Result != contract.ResultVerified {
		t.Fatalf("%+v", out)
	}
	if _, err := os.Stat(s.path(11)); err == nil || len(f.raw) != 0 {
		t.Fatal("preview installed something")
	}
}

func TestDeployStagesForTheNextBootAndBacksUp(t *testing.T) {
	f, s := rig(t)
	name := built(t, s)
	out := s.Deploy(task(map[string]any{"package": name}))
	if out.Result != contract.ResultAcknowledged || !strings.Contains(out.Detail, "Restart") {
		t.Fatalf("%+v", out)
	}
	want, _ := os.ReadFile(filepath.Join(s.packages(), name))
	got, err := os.ReadFile(s.path(11))
	if err != nil || string(got) != string(want) {
		t.Fatal(err)
	}
	if len(f.raw) != 1 || !strings.HasSuffix(f.raw[0], ",1") {
		t.Fatalf("%v", f.raw)
	}
	if found, _ := filepath.Glob(filepath.Join(s.Dir, "backups", "*", "LTEH_003.before")); len(found) != 1 {
		t.Fatal(found)
	}
	if found, _ := filepath.Glob(filepath.Join(s.Root, "mdota2", "wl-backup-*", "LTEH_003")); len(found) != 1 {
		t.Fatal(found)
	}
	w, err := s.Read()
	if err != nil || w.Applied || !strings.Contains(w.Result, "Restart") || *w.OndiskCombos != 2 {
		t.Fatalf("%+v %v", w, err)
	}
	f.combos = []string{"1A-3A", "1A-3A-7A"}
	if w, _ := s.Read(); !w.Applied || w.Result != "Applied" {
		t.Fatalf("%+v", w)
	}
}

func TestAnEmptyListCannotBeInstalledWithTheFeatureOn(t *testing.T) {
	f, s := rig(t)
	f.feature = true
	if out := s.BuildClear(task(nil)); out.Result != contract.ResultVerified {
		t.Fatalf("%+v", out)
	}
	found, _ := filepath.Glob(filepath.Join(s.packages(), "*.mcfopota"))
	name := filepath.Base(found[0])
	if out := s.Deploy(task(map[string]any{"package": name})); out.Result != contract.ResultFailed {
		t.Fatalf("%+v", out)
	}
	if _, err := os.Stat(s.path(11)); err == nil || len(f.raw) != 0 {
		t.Fatal("something was changed")
	}
	if out := s.Deploy(task(map[string]any{"package": name, "clear": true})); out.Result != contract.ResultAcknowledged {
		t.Fatalf("%+v", out)
	}
	if len(f.raw) != 1 || !strings.HasSuffix(f.raw[0], ",0") || f.feature {
		t.Fatalf("the feature must be off, and first: %v", f.raw)
	}
}

func TestAFeatureThatWillNotTurnOffStopsAClear(t *testing.T) {
	f, s := rig(t)
	f.feature = true
	s.BuildClear(task(nil))
	found, _ := filepath.Glob(filepath.Join(s.packages(), "*.mcfopota"))
	f.refuse = true
	if out := s.Deploy(task(map[string]any{"package": filepath.Base(found[0]), "clear": true})); out.Result != contract.ResultFailed {
		t.Fatalf("%+v", out)
	}
	if _, err := os.Stat(s.path(11)); err == nil {
		t.Fatal("a clear package was staged with the feature on")
	}
}

func TestAMixedSettingsUploadCannotReplaceStockSettings(t *testing.T) {
	f, s := rig(t)
	name := built(t, s)
	stock := fixture(t, "p35-stock-sbpid12.mcfopota")
	os.WriteFile(s.path(11), stock, 0o644)
	pure, _ := os.ReadFile(filepath.Join(s.packages(), name))
	mixed, _, err := mergeWhitelist(stock, pure)
	if err != nil {
		t.Fatal(err)
	}
	os.WriteFile(filepath.Join(s.packages(), name), mixed, 0o600)
	if out := s.Deploy(task(map[string]any{"package": name})); out.Result != contract.ResultFailed || len(f.raw) != 0 {
		t.Fatalf("%+v", out)
	}
	if got, _ := os.ReadFile(s.path(11)); string(got) != string(stock) {
		t.Fatal("the stock package was changed")
	}
}

func TestOtherFirmwareIsAdmittedButAnotherProfileIsRefused(t *testing.T) {
	f, s := rig(t)
	name := built(t, s)
	f.firmware = "OTHER"
	if out := s.Preview(task(map[string]any{"package": name})); out.Result != contract.ResultVerified {
		t.Fatalf("%+v", out)
	}
	if out := s.Deploy(task(map[string]any{"package": name})); out.Result != contract.ResultAcknowledged {
		t.Fatalf("%+v", out)
	}
	f.combos = []string{"1A-3A", "1A-3A-7A"} // activation at the external modem boundary
	if w, err := s.Read(); err != nil || !w.Applied {
		t.Fatalf("%+v %v", w, err)
	}
	f.sbpid = 15
	if out := s.Preview(task(map[string]any{"package": name})); out.Result != contract.ResultFailed || !strings.Contains(out.Detail, "another operator") {
		t.Fatalf("%+v", out)
	}
}

func TestPackageNamesStayInTheFolder(t *testing.T) {
	_, s := rig(t)
	name := built(t, s)
	good, _ := os.ReadFile(filepath.Join(s.packages(), name))
	os.WriteFile(filepath.Join(s.Dir, "outside.mcfopota"), good, 0o600)
	os.WriteFile(filepath.Join(s.packages(), "x.txt"), good, 0o600)
	for _, name := range []string{"../outside.mcfopota", "", "x.txt"} {
		if out := s.Preview(task(map[string]any{"package": name})); out.Result != contract.ResultFailed {
			t.Fatalf("%q: %+v", name, out)
		}
	}
}

func TestValidateReportsWithoutTheModem(t *testing.T) {
	if out := Validate("1A-3A", false, true, 0, 2); out["error"] != "" {
		t.Fatalf("%+v", out)
	}
	if out := Validate("not a combo", false, true, 0, 2); out["error"] == "" {
		t.Fatalf("%+v", out)
	}
}

func TestReadSaysWhatItFinds(t *testing.T) {
	f, s := rig(t)
	if w, err := s.Read(); err != nil || w.PackageKind != "none" || !w.Cleared {
		t.Fatalf("%+v %v", w, err)
	}
	os.WriteFile(s.path(11), fixture(t, "p35-stock-sbpid15.mcfopota"), 0o644)
	if w, _ := s.Read(); w.PackageKind != "stock-settings" {
		t.Fatalf("%+v", w)
	}
	f.feature = true
	if w, _ := s.Read(); w.Cleared {
		t.Fatalf("%+v", w)
	}
}

func jsonOf(t *testing.T, v any) string {
	t.Helper()
	raw, err := json.Marshal(v)
	if err != nil {
		t.Fatal(err)
	}
	return string(raw)
}

func TestLegacyFullFieldClearIsRefusedBeforeAnyModemOrFileChange(t *testing.T) {
	f, s := rig(t)
	f.feature = true
	_, header, err := s.template()
	if err != nil {
		t.Fatal(err)
	}
	legacy, err := buildValue(make([]byte, fieldBytes), header, 11)
	if err != nil {
		t.Fatal(err)
	}
	info, err := validatePackage(legacy)
	if err != nil || info.ClearBytes != fieldBytes {
		t.Fatalf("%+v %v", info, err)
	}
	if _, err = s.save("legacy-clear", legacy, nil); err != nil {
		t.Fatal(err)
	}
	out := s.Deploy(task(map[string]any{"package": "legacy-clear.mcfopota", "clear": true}))
	if out.Result != contract.ResultFailed || !strings.Contains(out.Detail, "rebuild") || len(f.raw) != 0 || !f.feature {
		t.Fatalf("%+v %v", out, f.raw)
	}
	if _, err = os.Stat(s.path(11)); !os.IsNotExist(err) {
		t.Fatal("legacy clear staged", err)
	}
}

func TestClearUsesOnlyTheEmptyStringTerminator(t *testing.T) {
	_, s := rig(t)
	name := clearBuilt(t, s)
	b, err := os.ReadFile(filepath.Join(s.packages(), name))
	if err != nil {
		t.Fatal(err)
	}
	info, err := validatePackage(b)
	if err != nil || info.ClearBytes != 1 || info.ComboCount != 0 {
		t.Fatalf("%+v %v", info, err)
	}
	c, err := decodeContainer(b)
	if err != nil {
		t.Fatal(err)
	}
	// Independently inspect the wire fields: one byte at index 0, no tail updates.
	if len(c.records) != 1 {
		t.Fatal(len(c.records))
	}
	r := c.records[0].raw
	pos := 12 + int(r[9])
	if le.Uint16(r[10:]) != 1 || le.Uint16(r[pos:]) != 2 || le.Uint16(r[pos+2:]) != 1 || string(r[pos+4:pos+6]) != "0$" || r[pos+6] != 0 {
		t.Fatalf("unexpected clear wire record %x", r)
	}
}
