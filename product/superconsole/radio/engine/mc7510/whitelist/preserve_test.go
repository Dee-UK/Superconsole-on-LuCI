package whitelist

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"modemctl/contract"
)

func inputFor(t *testing.T, baseline []byte, sbpid int, clear bool) []byte {
	t.Helper()
	h, err := packageTemplate(baseline)
	if err != nil {
		t.Fatal(err)
	}
	var b []byte
	if clear {
		b, err = buildClearPackage(h, sbpid)
	} else {
		b, err = buildPackage("1A-3A;3A-7A", h, sbpid)
	}
	if err != nil {
		t.Fatal(err)
	}
	return b
}
func stockDigest(c container) string {
	h := sha256.New()
	for _, r := range otherSettings(c).records {
		h.Write(r.raw)
	}
	return hex.EncodeToString(h.Sum(nil))
}

func TestRetainedStockRecordsSurviveSeedReplaceAndStringClear(t *testing.T) {
	for _, tc := range []struct {
		name           string
		sbpid, records int
	}{
		{"p35-stock-sbpid12.mcfopota", 12, 7}, {"p35-stock-sbpid15.mcfopota", 15, 80}, {"p38-stock-sbpid16.mcfopota", 16, 137},
	} {
		t.Run(tc.name, func(t *testing.T) {
			stock := fixture(t, tc.name)
			original, err := decodeContainer(stock)
			if err != nil {
				t.Fatal(err)
			}
			if len(original.records) != tc.records {
				t.Fatal(len(original.records))
			}
			current := stock
			for _, clear := range []bool{false, false, true} {
				incoming := inputFor(t, current, tc.sbpid, clear)
				merged, n, err := mergeWhitelist(current, incoming)
				if err != nil {
					t.Fatal(err)
				}
				c, err := decodeContainer(merged)
				if err != nil {
					t.Fatal(err)
				}
				if n != tc.records || !equalOtherSettings(original, c) || stockDigest(original) != stockDigest(c) {
					t.Fatal("stock settings changed")
				}
				info, err := installedInfo(merged)
				if err != nil || info.PreservedRecords != tc.records || info.ItemCount != tc.records+1 || info.SBPID == nil || *info.SBPID != tc.sbpid {
					t.Fatalf("%+v %v", info, err)
				}
				if clear && (info.ClearBytes != clearTerminatorBytes || info.ComboCount != 0) {
					t.Fatalf("%+v", info)
				}
				if !clear && info.ComboCount != 2 {
					t.Fatalf("%+v", info)
				}
				current = merged
			}
			t.Logf("%d non-whitelist records retained; digest %s", tc.records, stockDigest(original))
		})
	}
}

func TestStockPreservingStoreLifecycleAndIgnoredClearDetection(t *testing.T) {
	f, s := rig(t)
	f.sbpid = 16
	stock := fixture(t, "p38-stock-sbpid16.mcfopota")
	os.WriteFile(s.path(16), stock, 0o644)
	if out := s.Build(task(map[string]any{"text": "1A-3A\n3A-7A", "strict": true, "name": "seed"})); out.Result != contract.ResultVerified {
		t.Fatalf("%+v", out)
	}
	if out := s.Preview(task(map[string]any{"package": "seed.mcfopota"})); out.Result != contract.ResultVerified || !strings.Contains(out.Detail, "137 other settings") {
		t.Fatalf("%+v", out)
	}
	if len(f.raw) != 0 {
		t.Fatal("preview changed modem")
	}
	if out := s.Deploy(task(map[string]any{"package": "seed.mcfopota"})); out.Result != contract.ResultAcknowledged {
		t.Fatalf("%+v", out)
	}
	raw, err := os.ReadFile(s.path(16))
	if err != nil {
		t.Fatal(err)
	}
	seed, err := installedInfo(raw)
	if err != nil {
		t.Fatal(err)
	}
	// The external modem activates the installed target, then a fresh RPC reads it.
	f.combos = seed.Combinations
	os.WriteFile(s.Boot, []byte("boot-seeded"), 0o600)
	if w, err := s.Read(); err != nil || !w.Applied || w.Cleared {
		t.Fatalf("%+v %v", w, err)
	}
	if out := s.BuildClear(task(nil)); out.Result != contract.ResultVerified {
		t.Fatalf("%+v", out)
	}
	files, _ := filepath.Glob(filepath.Join(s.packages(), "SBPID16-clear-*.mcfopota"))
	if len(files) != 1 {
		t.Fatal(files)
	}
	if out := s.Deploy(task(map[string]any{"package": filepath.Base(files[0]), "clear": true})); out.Result != contract.ResultAcknowledged || f.feature {
		t.Fatalf("%+v", out)
	}
	os.WriteFile(s.Boot, []byte("boot-clear-ignored"), 0o600)
	if w, err := s.Read(); err != nil || w.Cleared || !strings.Contains(w.Result, "Clear verification failed after restart") {
		t.Fatalf("%+v %v", w, err)
	}
	current, _ := os.ReadFile(s.path(16))
	a, _ := decodeContainer(stock)
	b, err := decodeContainer(current)
	if err != nil || !equalOtherSettings(a, b) {
		t.Fatal("stock changed", err)
	}
	cleared, err := installedInfo(current)
	if err != nil || cleared.ClearBytes != clearTerminatorBytes {
		t.Fatal(err)
	}
	// Polish hardware: another boot returned AA CC rather than an empty string.
	// A staged zero-filled target and feature-off must not turn this into success.
	os.WriteFile(s.Boot, []byte("boot-clear-nontext"), 0o600)
	f.combos = []string{"\r\n" + string([]byte{0xaa, 0xcc}) + "\r\n"}
	if w, err := s.Read(); err == nil || w.Cleared || w.Applied {
		t.Fatalf("non-text modem reply accepted as cleared: %+v %v", w, err)
	}
	// This is a simulated successful external clear, not evidence of hardware success.
	f.combos = nil
	if w, err := s.Read(); err != nil || !w.Cleared || w.RunningCombos != 0 {
		t.Fatalf("%+v %v", w, err)
	}
	backups, _ := filepath.Glob(filepath.Join(s.Dir, "backups", "*", "MTK_OPOTA_SBPID_16.mcfopota"))
	found := false
	for _, p := range backups {
		got, _ := os.ReadFile(p)
		found = found || bytes.Equal(got, stock)
	}
	if !found {
		t.Fatal("exact signed stock rollback package not retained")
	}
}

func TestPreservationRefusesMalformedOrAmbiguousStockBeforeAnyChange(t *testing.T) {
	f, s := rig(t)
	stock := fixture(t, "p35-stock-sbpid12.mcfopota")
	name := built(t, s)
	for _, mutate := range []func([]byte){
		func(b []byte) { b = b[:len(b)-1]; os.WriteFile(s.path(11), b, 0o644) },
		func(b []byte) {
			h, _, _ := outerHeader(b)
			le.PutUint32(b[h+16:], 0xffffffff)
			os.WriteFile(s.path(11), b, 0o644)
		},
		func(b []byte) { le.PutUint32(b[44:], le.Uint32(b[40:])); os.WriteFile(s.path(11), b, 0o644) },
	} {
		mutate(append([]byte(nil), stock...))
		before, _ := os.ReadFile(s.path(11))
		if out := s.Deploy(task(map[string]any{"package": name})); out.Result != contract.ResultFailed || len(f.raw) != 0 {
			t.Fatalf("%+v", out)
		}
		after, _ := os.ReadFile(s.path(11))
		if !bytes.Equal(before, after) {
			t.Fatal("invalid baseline changed")
		}
	}
}

func TestAChangedInstalledPackageIsNotOverwrittenAfterPreservationPlanning(t *testing.T) {
	_, s := rig(t)
	stock := fixture(t, "p35-stock-sbpid12.mcfopota")
	os.WriteFile(s.path(11), stock, 0o644)
	name := built(t, s)
	p, err := s.prepare(task(map[string]any{"package": name}))
	if err != nil {
		t.Fatal(err)
	}
	changed := append([]byte(nil), stock...)
	changed[len(changed)-1] ^= 1
	os.WriteFile(s.path(11), changed, 0o644)
	if err := s.install(p, "changed-baseline"); err == nil {
		t.Fatal("concurrent change was overwritten")
	}
	got, _ := os.ReadFile(s.path(11))
	if !bytes.Equal(got, changed) {
		t.Fatal("concurrent settings changed")
	}
}

func TestClearIntentCannotInstallANonemptyList(t *testing.T) {
	f, s := rig(t)
	name := built(t, s)
	if out := s.Deploy(task(map[string]any{"package": name, "clear": true})); out.Result != contract.ResultFailed || len(f.raw) != 0 {
		t.Fatalf("%+v", out)
	}
	if _, err := os.Stat(s.path(11)); !os.IsNotExist(err) {
		t.Fatal("nonempty package installed as a clear", err)
	}
}

// Optional read-only hardware acceptance of locally captured artifacts; never
// opens a device or changes the modem. Inputs remain private and out of Git.
func TestHardwareArtifactsPreserveStockSettings(t *testing.T) {
	before, after := os.Getenv("SC_CA_BASELINE"), os.Getenv("SC_CA_INSTALLED")
	if before == "" || after == "" {
		t.Skip("optional private hardware artifacts not supplied")
	}
	a, err := os.ReadFile(before)
	if err != nil {
		t.Fatal(err)
	}
	b, err := os.ReadFile(after)
	if err != nil {
		t.Fatal(err)
	}
	original, err := decodeContainer(a)
	if err != nil {
		t.Fatal(err)
	}
	current, err := decodeContainer(b)
	if err != nil {
		t.Fatal(err)
	}
	if !equalOtherSettings(original, current) {
		t.Fatal("hardware artifact changed non-whitelist settings")
	}
	info, err := installedInfo(b)
	if err != nil {
		t.Fatal(err)
	}
	t.Logf("%d stock records unchanged (%s); installed %d combinations, clear bytes %d; package %s", info.PreservedRecords, stockDigest(original), info.ComboCount, info.ClearBytes, info.SHA256)
}

func FuzzSettingsContainer(f *testing.F) {
	for _, name := range []string{"p35-stock-sbpid12.mcfopota", "p35-stock-sbpid15.mcfopota", "p38-stock-sbpid16.mcfopota", "p38-whitelist.mcfopota"} {
		if b, err := os.ReadFile("../../drivers/mc7510/testdata/" + name); err == nil {
			f.Add(b)
		}
	}
	f.Fuzz(func(t *testing.T, b []byte) {
		c, err := decodeContainer(b)
		if err != nil {
			return
		}
		out, err := encodeContainer(c)
		if err != nil {
			t.Fatal(err)
		}
		again, err := decodeContainer(out)
		if err != nil {
			t.Fatal(err)
		}
		if !equalOtherSettings(c, again) || len(c.records) != len(again.records) {
			t.Fatal("round trip lost settings")
		}
		for i, r := range c.records {
			if !bytes.Equal(r.raw, again.records[i].raw) {
				t.Fatal("record changed")
			}
		}
	})
}
