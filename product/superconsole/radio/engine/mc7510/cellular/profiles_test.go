package cellular

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestProfileSaveRetainsAndRedactsPassword(t *testing.T) {
	d := Device{Dir: filepath.Join(t.TempDir(), "cellular")}
	base, _, err := d.profileLibrary()
	if err != nil {
		t.Fatal(err)
	}
	p := profileEdit{Profile: Profile{ID: "p1", Name: "Main", APN: "data.example", IPType: "3", RoamingType: "1", Auth: "1", Password: "test-secret"}}
	save := func(revision string) (map[string]any, error) {
		return d.SaveProfiles(map[string]any{"revision": revision, "profiles": []profileEdit{p}})
	}
	view, err := save(base.Revision)
	if err != nil {
		t.Fatal(err)
	}
	encoded, err := json.Marshal(view)
	if err != nil || strings.Contains(string(encoded), "test-secret") || !strings.Contains(string(encoded), `"password_set":true`) {
		t.Fatalf("secret handling: %s (%v)", encoded, err)
	}
	if _, err := save(base.Revision); err == nil {
		t.Fatal("accepted a stale revision")
	}
	p.Password = ""
	view, err = save(view["revision"].(string))
	if err != nil {
		t.Fatal(err)
	}
	l, err := loadLibrary(d.Dir)
	if err != nil || l.Profiles[0].Password != "test-secret" {
		t.Fatal("blank edit failed to retain password")
	}
	p.ClearPassword = true
	if _, err := save(view["revision"].(string)); err != nil {
		t.Fatal(err)
	}
	l, err = loadLibrary(d.Dir)
	st, statErr := os.Stat(filepath.Join(d.Dir, "profiles.json"))
	if err != nil || statErr != nil || l.Profiles[0].Password != "" || st.Mode().Perm() != 0600 {
		t.Fatal("clear or private file permissions failed")
	}
}

func TestProfileSaveSeedsStockWithoutChangingConnection(t *testing.T) {
	d, h := fixture(t)
	if err := os.Remove(filepath.Join(d.Dir, "profiles.json")); err != nil {
		t.Fatal(err)
	}
	h.auto["password"] = "stock-test-secret"
	view, err := d.Profiles()
	if err != nil || view["persisted"] != false {
		t.Fatalf("seed unavailable: %v", err)
	}
	profiles := view["profiles"].([]map[string]any)
	if len(profiles) != 1 || profiles[0]["apn"] != "original.example" || profiles[0]["password_set"] != true {
		t.Fatalf("unexpected seed: %#v", profiles)
	}
	if _, err := d.SaveProfiles(view); err != nil {
		t.Fatal(err)
	}
	l, err := loadLibrary(d.Dir)
	if err != nil || l.Profiles[0].Password != "stock-test-secret" || len(h.sequence) != 0 || !h.up {
		t.Fatal("seed save did not preserve the stock settings")
	}
}
