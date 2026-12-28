//go:build !operatortool

package y5

import (
	"net/http"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"testing"
)

func TestNativeRadioHasNoGPClientAndOnlyFixedWorkflows(t *testing.T) {
	home := t.TempDir()
	t.Setenv("HOME", home)
	p := filepath.Join(home, ".config/y5ctl")
	_ = os.MkdirAll(p, 0700)
	_ = os.WriteFile(filepath.Join(p, "config.json"), []byte("invalid user config must never be read"), 0600)
	w, e := OpenNativeRadio(nil, t.TempDir())
	if e != nil {
		t.Fatal(e)
	}
	defer w.Close()
	d := w.(*driver)
	if d.client != nil || d.cfgv.Router != "" || d.cfgv.Username != "" || d.cfgv.TokenCache != "" || d.cfgv.Password != "" {
		t.Fatal("native worker created GP client or credentials")
	}
	paths := []string{}
	w.RegisterRadioWorkflows(func(p string, _ func(*http.Request) (any, error)) { paths = append(paths, p) })
	want := []string{"/api/x/network-scan", "/api/x/network-scan/start", "/api/x/network-scan/stop", "/api/x/cell-lock/state", "/api/x/cell-lock/apply", "/api/x/wl/state", "/api/x/wl/expand", "/api/x/wl/packages", "/api/x/wl/build", "/api/x/wl/clear-package", "/api/x/wl/deploy"}
	sort.Strings(paths)
	sort.Strings(want)
	if !reflect.DeepEqual(paths, want) {
		t.Fatalf("unexpected native workflows: %v", paths)
	}
}
