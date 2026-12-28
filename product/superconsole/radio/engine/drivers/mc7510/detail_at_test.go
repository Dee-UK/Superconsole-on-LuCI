//go:build operatortool

package mc7510

import (
	"bytes"
	"context"
	"modemctl/core"
	"os"
	"path/filepath"
	"reflect"
	"testing"
)

func TestDetailATRejectsOtherCommands(t *testing.T) {
	for _, command := range []string{"AT+CFUN=1", "AT+EDMFAPP=6,4\rAT+CFUN=1", "AT+EDMFAPP=6,7"} {
		if _, err := detailATOverSSH(Config{}, command); err == nil {
			t.Fatalf("accepted %q", command)
		}
	}
}

// Explicit opt-in: reads PHY/path telemetry without changing modem settings.
func TestLiveDetail(t *testing.T) {
	path := os.Getenv("MODEMCTL_LIVE_DETAIL_CONFIG")
	if path == "" {
		t.Skip("live modem test is opt-in")
	}
	cfg, err := loadConfig(path)
	if err != nil {
		t.Fatal(err)
	}
	d := &driver{cfg: cfg, client: newClient(cfg)}
	detail, err := d.Detail()
	if err != nil {
		t.Fatal(err)
	}
	if len(detail.Carriers) == 0 || len(detail.Paths) == 0 {
		t.Fatalf("missing telemetry: carriers=%d paths=%d warning=%s", len(detail.Carriers), len(detail.Paths), detail.Warning)
	}
	t.Logf("source=%s carriers=%d paths=%d warning=%s", detail.Source, len(detail.Carriers), len(detail.Paths), detail.Warning)
	bands, err := d.Bands()
	if err != nil {
		t.Fatal("live band read:", err)
	}
	t.Logf("band groups read: %d", len(bands.Groups))
	status, err := d.Status()
	if err != nil {
		t.Fatal("live status:", err)
	}
	t.Logf("network mode: %s", status.Mode)

}

func TestDecodeATWhitelist(t *testing.T) {
	for _, raw := range []string{"+ECACOMB: \"1AA-3A\"", "+ECACOMB: \"1AA-3A\"\r\nERROR", "OK", "+ECACOMB: \"1AA-3A;\"\r\nOK", "+ECACOMB: \"\"\n+ECACOMB: \"1AA-3A\"\nOK"} {
		if _, e := decodeATWhitelist(raw); e == nil {
			t.Fatalf("accepted malformed read: %q", raw)
		}
	}
	for _, body := range []string{"", "\r\n", "1AA-3A;3A-7AA"} {
		got, e := decodeATWhitelist("+ECACOMB: \"" + body + "\"\r\nOK")
		if e != nil {
			t.Fatal(e)
		}
		if body == "1AA-3A;3A-7AA" && len(got) != 2 {
			t.Fatal(got)
		}
	}
}
func TestLiveWhitelistReadAgreement(t *testing.T) {
	path := os.Getenv("MODEMCTL_LIVE_DETAIL_CONFIG")
	if path == "" {
		t.Skip("live modem test is opt-in")
	}
	cfg, e := loadConfig(path)
	if e != nil {
		t.Fatal(e)
	}
	raw, e := detailATOverSSH(cfg, "AT+ECACOMB=0,0")
	if e != nil {
		t.Fatal(e)
	}
	at, e := decodeATWhitelist(raw)
	if e != nil {
		t.Fatal(e)
	}
	nv, e := devRead(cfg, wlDevLTEH)
	if e != nil {
		t.Fatal(e)
	}
	disk, e := decodeRunningWhitelist(nv)
	if e != nil {
		t.Fatal(e)
	}
	if !reflect.DeepEqual(at, disk) {
		t.Fatalf("AT and NVRAM differ: %d / %d entries", len(at), len(disk))
	}
	t.Logf("Direct AT and NVRAM agree: %d combinations", len(at))
}

func TestLiveCompleteWhitelistAndAccess(t *testing.T) {
	path := os.Getenv("MODEMCTL_LIVE_DETAIL_CONFIG")
	if path == "" {
		t.Skip("live read-only check is opt-in")
	}
	cfg, e := loadConfig(path)
	if e != nil {
		t.Fatal(e)
	}
	state, e := liveState(cfg)
	if e != nil {
		t.Fatal(e)
	}
	t.Logf("Complete whitelist state read succeeded for SBPID %d", state.ActiveSBPID)
	d := &driver{cfg: cfg, client: newClient(cfg)}
	d.client.token = "expired-test-token"
	if _, e = d.Status(); e != nil {
		t.Fatal("public status with stale token:", e)
	}
	if _, e = d.apiAccess(nil); e != nil {
		t.Fatal(e)
	}
	t.Log("Public status succeeded with a stale token; access check completed")
}

// Only reads identity, operator and template; does not deploy a package.
func TestLiveWhitelistBuildTemplate(t *testing.T) {
	path := os.Getenv("MODEMCTL_LIVE_DETAIL_CONFIG")
	if path == "" {
		t.Skip("live read-only check is opt-in")
	}
	cfg, err := loadConfig(path)
	if err != nil {
		t.Fatal(err)
	}
	sbpid, header, err := pullHeader(cfg)
	if err != nil {
		t.Fatal(err)
	}
	if len(header) == 0 {
		t.Fatal("empty template")
	}
	data, err := buildPackage("1AA-3A", header, sbpid)
	if err != nil {
		t.Fatal(err)
	}
	info, err := validatePackage(data)
	if err != nil {
		t.Fatal(err)
	}
	if info.ComboCount != 1 || info.SBPID == nil || *info.SBPID != sbpid {
		t.Fatal("package round-trip mismatch")
	}
	clear, err := buildClearPackage(header, sbpid)
	if err != nil {
		t.Fatal(err)
	}
	clearInfo, err := validatePackage(clear)
	if err != nil || clearInfo.ClearBytes != wlFieldArrayBytes || clearInfo.ComboCount != 0 {
		t.Fatalf("clear package round-trip mismatch: %+v %v", clearInfo, err)
	}
	t.Logf("Verified compatible firmware and local build/clear packages using live template for SBPID %d", sbpid)
}

func TestLivePartitionInventory(t *testing.T) {
	path := os.Getenv("MODEMCTL_LIVE_DETAIL_CONFIG")
	if path == "" {
		t.Skip("live read-only check is opt-in")
	}
	cfg, e := loadConfig(path)
	if e != nil {
		t.Fatal(e)
	}
	d := &driver{cfg: cfg}
	stream, e := d.BackupStream()
	if e != nil {
		t.Fatal(e)
	}
	parts, e := core.ListPartitions(context.Background(), stream)
	if e != nil {
		t.Fatal(e)
	}
	for _, p := range parts {
		t.Logf("%s %s %d", p.Device, p.Name, p.Size)
	}
}

func TestLivePartitionBackupAndBrowse(t *testing.T) {
	path := os.Getenv("MODEMCTL_LIVE_DETAIL_CONFIG")
	if path == "" {
		t.Skip("live read-only check is opt-in")
	}
	cfg, e := loadConfig(path)
	if e != nil {
		t.Fatal(e)
	}
	d := &driver{cfg: cfg}
	stream, e := d.BackupStream()
	if e != nil {
		t.Fatal(e)
	}
	ctx := context.Background()
	parts, e := core.ListPartitions(ctx, stream)
	if e != nil {
		t.Fatal(e)
	}
	found := false
	for _, p := range parts {
		if p.Name == "misc" && p.Size <= 1<<20 {
			found = true
			if e = core.BackupPartitions(ctx, stream, filepath.Join(t.TempDir(), "sample"), "MC7510", []core.Partition{p}, func(string, ...any) {}); e != nil {
				t.Fatal(e)
			}
			t.Log("Small partition read, local image and checksum completed")
		}
	}
	if !found {
		t.Fatal("no expected small test partition")
	}
	mounts, e := core.ListPartitionMounts(ctx, stream)
	if e != nil {
		t.Fatal(e)
	}
	if len(mounts) == 0 {
		t.Fatal("no mounts")
	}
	for _, m := range mounts {
		t.Logf("Mounted: %s %s %s", m.Device, m.Path, m.Filesystem)
	}
	files, e := core.BrowsePartition(ctx, stream, mounts[0], "")
	if e != nil {
		t.Fatal(e)
	}
	t.Logf("Read-only directory listing returned %d entries", len(files))
	// Use a small, static web asset to check file downloads without exposing data.
	for _, m := range mounts {
		if m.Path == "/www" {
			entries, e := core.BrowsePartition(ctx, stream, m, "")
			if e != nil {
				t.Fatal(e)
			}
			for _, f := range entries {
				if f.Kind == "file" && f.Size > 0 && f.Size < 1<<20 {
					var out bytes.Buffer
					if e = core.ReadPartitionFile(ctx, stream, m, f.Name, f.Size, &out); e != nil {
						t.Fatal(e)
					}
					if int64(out.Len()) != f.Size {
						t.Fatal("download size mismatch")
					}
					t.Log("Static web file downloaded successfully")
					return
				}
			}
		}
	}
	t.Fatal("no small web file available for download verification")
}
