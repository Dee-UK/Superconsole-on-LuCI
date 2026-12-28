package whitelist

import (
	"os"
	"path/filepath"
	"strings"
	"testing"

	"modemctl/contract"
)

func clearBuilt(t *testing.T, s Store) string {
	t.Helper()
	if out := s.BuildClear(task(nil)); out.Result != contract.ResultVerified {
		t.Fatalf("%+v", out)
	}
	found, _ := filepath.Glob(filepath.Join(s.packages(), "SBPID11-clear-*.mcfopota"))
	if len(found) != 1 {
		t.Fatal(found)
	}
	return filepath.Base(found[0])
}

func TestClearTracksTheRestartAndStillRequiresEmptyModemReadback(t *testing.T) {
	f, s := rig(t)
	f.feature = true
	f.combos = []string{"1A-3A", "1A-3A-7A"}
	name := clearBuilt(t, s)
	if out := s.Deploy(task(map[string]any{"package": name, "clear": true})); out.Result != contract.ResultAcknowledged {
		t.Fatalf("%+v", out)
	}
	if f.feature {
		t.Fatal("clear left feature 909 enabled")
	}
	w, err := s.Read()
	if err != nil || w.Cleared || w.RunningCombos != 2 || !strings.Contains(w.Result, "Restart the modem") {
		t.Fatalf("%+v %v", w, err)
	}
	// A real external reboot can leave the modem list unchanged, as in the reported defect.
	if err := os.WriteFile(s.Boot, []byte("boot-after"), 0o600); err != nil {
		t.Fatal(err)
	}
	w, err = s.Read()
	if err != nil || w.Cleared || w.Applied || !strings.Contains(w.Result, "Clear verification failed after restart") || !strings.Contains(w.Result, "2 running") || strings.Contains(w.Result, "Restart the modem") {
		t.Fatalf("%+v %v", w, err)
	}
	f.combos = nil
	w, err = s.Read()
	if err != nil || !w.Cleared || w.Result != "Cleared" {
		t.Fatalf("%+v %v", w, err)
	}
}

func TestAnInstallReceiptCannotVerifyAnotherPackageOrProfile(t *testing.T) {
	for _, which := range []string{"hash", "profile", "unfinished", "missing"} {
		t.Run(which, func(t *testing.T) {
			f, s := rig(t)
			f.combos = []string{"1A-3A"}
			name := clearBuilt(t, s)
			if out := s.Deploy(task(map[string]any{"package": name, "clear": true})); out.Result != contract.ResultAcknowledged {
				t.Fatalf("%+v", out)
			}
			raw, err := os.ReadFile(filepath.Join(s.packages(), name))
			if err != nil {
				t.Fatal(err)
			}
			info, err := validatePackage(raw)
			if err != nil {
				t.Fatal(err)
			}
			r := installReceipt{SBPID: 11, SHA256: info.SHA256, Clear: true, Boot: "boot-before", Installed: true}
			switch which {
			case "hash":
				r.SHA256 = "another"
			case "profile":
				r.SBPID = 15
			case "unfinished":
				r.Installed = false
			}
			if err := s.saveReceipt(r); err != nil {
				t.Fatal(err)
			}
			if which == "missing" {
				os.Remove(filepath.Join(s.Dir, "install-receipt.json"))
			}
			os.WriteFile(s.Boot, []byte("boot-after"), 0o600)
			w, err := s.Read()
			if err != nil || w.Cleared || strings.Contains(w.Result, "after restart") || !strings.Contains(w.Result, "Not cleared") {
				t.Fatalf("%+v %v", w, err)
			}
		})
	}
}

func TestAnUnrecordableInstallDoesNotWriteTheModemOrStageAPackage(t *testing.T) {
	f, s := rig(t)
	f.feature = true
	name := clearBuilt(t, s)
	if err := os.Mkdir(filepath.Join(s.Dir, "install-receipt.json.new"), 0o700); err != nil {
		t.Fatal(err)
	}
	out := s.Deploy(task(map[string]any{"package": name, "clear": true}))
	if out.Result != contract.ResultFailed || !strings.Contains(out.Detail, "nothing was changed") || len(f.raw) != 0 || !f.feature {
		t.Fatalf("%+v %v", out, f.raw)
	}
	if _, err := os.Stat(s.path(11)); !os.IsNotExist(err) {
		t.Fatal("package staged before receipt was saved", err)
	}
}

func TestAnotherLIDWithTheSameGIDIsNotAWhitelist(t *testing.T) {
	f, s := rig(t)
	name := built(t, s)
	raw, err := os.ReadFile(filepath.Join(s.packages(), name))
	if err != nil {
		t.Fatal(err)
	}
	le.PutUint32(raw[32:], lid+1)
	h, _, _ := outerHeader(raw)
	le.PutUint32(raw[h+20:], lid+1)
	le.PutUint32(raw[h+24:], lid+1)
	isStock, err := packageWithoutWhitelist(raw)
	if err != nil || !isStock {
		t.Fatal(isStock, err)
	}
	os.WriteFile(s.path(11), raw, 0o644)
	f.combos = []string{"1A-3A"}
	w, err := s.Read()
	if err != nil || w.PackageKind != "stock-settings" || w.Cleared || !strings.Contains(w.Result, "modem reports 1 running") {
		t.Fatalf("%+v %v", w, err)
	}
}

// Observed P38 boundary: the first boot cleared NVRAM, while the AT readback
// still exposed the pre-boot list. A second boot re-reads persistent storage.
func TestStringClearSeparatesSavedEmptyStateFromRunningReadback(t *testing.T) {
	f, s := rig(t)
	f.feature = true
	f.combos = []string{"1A-3A", "3A-7A"}
	name := clearBuilt(t, s)
	if out := s.Deploy(task(map[string]any{"package": name, "clear": true})); out.Result != contract.ResultAcknowledged {
		t.Fatalf("%+v", out)
	}
	installed, err := os.ReadFile(s.path(11))
	if err != nil {
		t.Fatal(err)
	}
	saved := make([]byte, 8308)
	copy(saved, []byte("LID\x00003\x00"))
	le.PutUint32(saved[8:], lid)
	le.PutUint32(saved[12:], 2)
	le.PutUint32(saved[16:], 4034)
	if err := os.WriteFile(s.lteh(), saved, 0o600); err != nil {
		t.Fatal(err)
	}
	os.WriteFile(s.Boot, []byte("boot-first-clear"), 0o600)
	w, err := s.Read()
	if err != nil || w.Cleared || w.Applied || w.RunningCombos != 2 || !strings.Contains(w.Result, "Saved whitelist is empty") || !strings.Contains(w.Result, "Restart once more") {
		t.Fatalf("%+v %v", w, err)
	}
	for _, bad := range []string{"nonempty", "header", "short"} {
		b := append([]byte(nil), saved...)
		switch bad {
		case "nonempty":
			b[160] = '1'
		case "header":
			b[8] ^= 1
		case "short":
			b = b[:160]
		}
		os.WriteFile(s.lteh(), b, 0o600)
		w, err = s.Read()
		if err != nil || w.Cleared || !strings.Contains(w.Result, "Clear verification failed") {
			t.Fatalf("%s: %+v %v", bad, w, err)
		}
	}
	os.WriteFile(s.lteh(), saved, 0o600)
	os.WriteFile(s.Boot, []byte("boot-second-clear"), 0o600)
	f.combos = nil
	w, err = s.Read()
	if err != nil || !w.Cleared || w.Result != "Cleared" {
		t.Fatalf("%+v %v", w, err)
	}
	after, err := os.ReadFile(s.path(11))
	if err != nil || string(after) != string(installed) {
		t.Fatal("readback changed installed package", err)
	}
	if len(f.raw) != 1 || f.feature {
		t.Fatalf("readback wrote modem or re-enabled feature: %v", f.raw)
	}
}
