package y5

import (
	"bytes"
	"context"
	"modemctl/core"
	"os"
	"path/filepath"
	"testing"
)

func TestLiveY5PartitionBackupAndBrowse(t *testing.T) {
	path := os.Getenv("MODEMCTL_LIVE_Y5_CONFIG")
	if path == "" {
		t.Skip("live read-only check is opt-in")
	}
	cfg, e := loadConfig(path)
	if e != nil {
		t.Fatal(e)
	}
	d := &driver{cfgv: cfg}
	stream, e := d.BackupStream()
	if e != nil {
		t.Fatal(e)
	}
	ctx := context.Background()
	parts, e := core.ListPartitions(ctx, stream)
	if e != nil {
		t.Fatal(e)
	}
	for _, p := range parts {
		t.Logf("%s %s %d", p.Device, p.Name, p.Size)
	}
	found := false
	for _, p := range parts {
		if p.Size <= 1<<20 {
			found = true
			e = core.BackupPartitions(ctx, stream, filepath.Join(t.TempDir(), "sample"), "Y5", []core.Partition{p}, func(string, ...any) {})
			if e != nil {
				t.Fatal(e)
			}
			t.Log("Small partition backup and checksum passed")
			break
		}
	}
	if !found {
		t.Fatal("no small partition available for test")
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
	entries, e := core.BrowsePartition(ctx, stream, mounts[0], "")
	if e != nil {
		t.Fatal(e)
	}
	t.Logf("Directory listing: %d entries", len(entries))
	// Only download public firmware information, never configuration/keys.
	downloaded := false
	for _, m := range mounts {
		if m.Path == "/rom" || m.Path == "/" {
			var b bytes.Buffer
			entries, e := core.BrowsePartition(ctx, stream, m, "etc")
			if e != nil {
				continue
			}
			for _, f := range entries {
				if f.Name == "openwrt_release" && f.Kind == "file" {
					e = core.ReadPartitionFile(ctx, stream, m, "etc/openwrt_release", f.Size, &b)
					if e != nil {
						t.Fatal(e)
					}
					downloaded = true
					t.Log("Static firmware information file download passed")
				}
			}
		}
	}
	if !downloaded {
		t.Log("No public firmware file on a supported mount; file download not verified on Y5")
	}
	if _, e = sshAT(cfg, "ATI"); e != nil {
		t.Fatal("direct ATCI identity read:", e)
	}
	if _, _, _, e = readEDMFAPPBatch(cfg); e != nil {
		t.Fatal("direct ATCI carrier reads:", e)
	}
	t.Log("Direct ATCI identity and carrier reads passed")
}
