package core

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestPartitionInventory(t *testing.T) {
	p, e := parsePartitions("block\tmmcblk0p1\t2\tboot\nblock\tmmcblk0boot0\t8\t\nmtd\tmtd0\t4096\tfirmware\n")
	if e != nil || len(p) != 3 || p[1].Size != 1024 || p[2].Size != 4096 {
		t.Fatalf("%+v %v", p, e)
	}
	for _, s := range []string{"block\tmmcblk0\t1\twhole", "block\tmmcblk0rpmb\t1\trpmb", "block\tmmcblk0p1;id\t1\tbad", "mtd\t../../x\t1\tx", "mtd\tmtd0\t-1\tx", "mtd\tmtd0\t1\tx\nmtd\tmtd0\t1\ty", "block\tmmcblk0p1\t9223372036854775807\tx"} {
		if _, e := parsePartitions(s); e == nil {
			t.Fatalf("accepted %q", s)
		}
	}
}
func TestPartitionBackupIntegrity(t *testing.T) {
	for _, mode := range []string{"ok", "short", "long", "failure", "cancel", "changed"} {
		t.Run(mode, func(t *testing.T) {
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			p := Partition{"mtd0", "firmware", 4, "mtd"}
			calls := 0
			stream := func(ctx context.Context, cmd string, w io.Writer) error {
				calls++
				if cmd == partitionInventory {
					size := "4"
					if mode == "changed" {
						size = "5"
					}
					_, e := io.WriteString(w, "mtd\tmtd0\t"+size+"\tfirmware\n")
					return e
				}
				if cmd != "cat /dev/mtd0" {
					t.Fatal(cmd)
				}
				if mode == "cancel" {
					cancel()
					return ctx.Err()
				}
				if mode == "failure" {
					io.WriteString(w, "ab")
					return errors.New("connection lost")
				}
				data := "abcd"
				if mode == "short" {
					data = "ab"
				}
				if mode == "long" {
					data = "abcde"
				}
				_, e := io.WriteString(w, data)
				return e
			}
			dir := filepath.Join(t.TempDir(), "backup")
			e := BackupPartitions(ctx, stream, dir, "test", []Partition{p}, nil)
			if (e == nil) != (mode == "ok") {
				t.Fatalf("%s %v", mode, e)
			}
			b, e := os.ReadFile(filepath.Join(dir, "manifest.json"))
			if e != nil {
				t.Fatal(e)
			}
			var m BackupManifest
			if e = json.Unmarshal(b, &m); e != nil {
				t.Fatal(e)
			}
			if m.Complete != (mode == "ok") {
				t.Fatal("false completion")
			}
			if mode == "ok" {
				sum := sha256.Sum256([]byte("abcd"))
				if m.Images[0].SHA256 != hex.EncodeToString(sum[:]) {
					t.Fatal("checksum")
				}
				if _, e = os.Stat(filepath.Join(dir, "mtd0.img")); e != nil {
					t.Fatal(e)
				}
			} else if _, e = os.Stat(filepath.Join(dir, "mtd0.img")); !os.IsNotExist(e) {
				t.Fatal("failed image presented as complete")
			}
			if mode == "changed" && calls != 1 {
				t.Fatal("read changed device")
			}
		})
	}
}
func TestBrowserTraversalAndNames(t *testing.T) {
	stream := func(context.Context, string, io.Writer) error { t.Fatal("traversal reached modem"); return nil }
	for _, p := range []string{"../etc", "a/../b", "/etc", "a\x00b"} {
		if _, e := browserGuard(context.Background(), stream, PartitionMount{}, p); e == nil {
			t.Fatal(p)
		}
	}
	files, e := parseFileEntries("file\x0012\x00quote' and\nnewline\x00directory\x000\x00sub\x00")
	if e != nil || len(files) != 2 {
		t.Fatalf("%v %v", files, e)
	}
	if !strings.Contains(shellArgument("a'b"), "'\"'\"'") {
		t.Fatal("shell quote")
	}
	for _, v := range []string{"file\x00-1\x00bad\x00", "file\x001\x00../bad\x00", "file\x001\x00..\x00", "file\x001\x00missing"} {
		if _, e := parseFileEntries(v); e == nil {
			t.Fatal("accepted malformed listing")
		}
	}
}
