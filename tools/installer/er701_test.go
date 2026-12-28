package main

import (
	"encoding/json"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

func TestER701NeverInstalls(t *testing.T) {
	for _, mode := range []string{"install", "status", "switch", "app"} {
		for _, check := range []bool{false, true} {
			calls := 0
			_, e := identify(func(string, io.Reader) (string, error) { calls++; return "ER701", nil }, options{mode: mode, check: check})
			if (e == nil) != (mode == "status" || mode == "install" && check) || calls != 1 {
				t.Fatal(mode, check, e)
			}
		}
	}
}

// Replay the reviewed geometry, without mounting images or touching hardware.
func TestER701(t *testing.T) {
	data, err := os.ReadFile("../../../../qualification/kernel/evidence/er701-board-capture-20261203.json")
	if err != nil {
		t.Fatal(err)
	}
	var board struct {
		Observed struct {
			Storage struct {
				Partitions []struct {
					Index, Bytes int
					Label        string
				}
			}
		}
	}
	if e := json.Unmarshal(data, &board); e != nil || len(board.Observed.Storage.Partitions) != 53 {
		t.Fatal("missing board capture", e)
	}
	for _, tc := range []string{"heritage", "stock", "badboot", "mixed", "duplicate", "size", "wrongroot", "multi", "header", "other"} {
		t.Run(tc, func(t *testing.T) {
			dir := t.TempDir()
			put := func(name, value string) {
				path := filepath.Join(dir, name)
				if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil {
					t.Fatal(err)
				}
				if err := os.WriteFile(path, []byte(value), 0600); err != nil {
					t.Fatal(err)
				}
			}
			disk := "mmcblk1"
			dt := "tplink,er701-5g-outdoor\x00mediatek,mt6990\x00"
			cmdline := "bootslot=b er701.openwrt=1"
			if tc == "stock" || tc == "badboot" {
				disk = "mmcblk0"
				dt = "mediatek,evb6990_cpe_mt7990_emmc\x00"
				cmdline = "bootslot=a root=/dev/mmcblk0p26"
			}
			if tc == "other" {
				dt = "other\x00"
			}
			if tc == "wrongroot" {
				cmdline += " root=PARTLABEL=rootfs_a"
			}
			if tc == "multi" {
				cmdline += " bootslot=b"
			}
			put("proc/device-tree/compatible", dt)
			put("proc/cmdline", cmdline)
			for _, p := range board.Observed.Storage.Partitions {
				name := fmt.Sprintf("%sp%d", disk, p.Index)
				if tc == "mixed" && p.Label == "boot_b" {
					name = "mmcblk0p38"
				}
				if tc == "size" && p.Label == "boot_a" {
					p.Bytes /= 2
				}
				put("sys/class/block/"+name+"/uevent", "PARTNAME="+p.Label+"\n")
				put("sys/class/block/"+name+"/size", fmt.Sprintln(p.Bytes/512))
				text := ""
				if p.Label == "misc" && tc != "header" {
					text = strings.Repeat("\x00", 2052) + "BCAB\x01\x02\x00\x00"
				}
				put("dev/"+name, text)
			}
			if tc == "duplicate" {
				put("sys/class/block/mmcblk2p1/uevent", "PARTNAME=misc\n")
			}
			pin := "db80a63359b9292c79f58b87f3b3acb2137b5d008c993df7bf0e25c51a57d127"
			if tc == "badboot" {
				pin = "wrong"
			}
			run := func(body string) (string, error) {
				s := strings.NewReplacer("/sys/class", dir+"/sys/class", "/proc/", dir+"/proc/", "/dev/$", dir+"/dev/$", "[ -b ", "[ -f ").Replace(body)
				// Leave the literal root=/dev/... in the boot arguments intact.
				s = strings.ReplaceAll(s, "root="+dir+"/dev/", "root=/dev/")
				c := exec.Command("sh", "-s")
				c.Stdin = strings.NewReader("id(){ echo 0; }\nuci(){ :; }\nsha256sum(){ echo " + pin + "; }\n" + s)
				v, e := c.CombinedOutput()
				return strings.TrimSpace(string(v)), e
			}
			if v, e := run(probe); v != "ER701" || e != nil {
				t.Fatal(v, e)
			}
			v, e := run(er701Inventory)
			if (e == nil) != (tc == "heritage" || tc == "stock") {
				t.Fatal(v, e)
			}
			if e == nil && !strings.Contains(v, "Inventory only") {
				t.Fatal(v)
			}
		})
	}
}

func TestGenericMC7510(t *testing.T) {
	dir := t.TempDir()
	for _, withMarker := range []bool{false, true} {
		if withMarker {
			if e := os.Mkdir(dir+"/ow25", 0700); e != nil {
				t.Fatal(e)
			}
		}
		c := exec.Command("sh", "-s")
		c.Stdin = strings.NewReader(`id(){ echo 0; }
uci(){ echo BD_LIVUKMC7510V1.0.0B05; }
ubus(){ echo '{"model": "MediaTek evb6990_cpe_mt7990_emmc", "board_name": "MediaTek generic board"}'; }
` + strings.NewReplacer("/rom/", dir+"/", "/tmp/ow25", dir+"/tmp-ow25", "/sys/class", dir+"/sys", "/proc/", dir+"/proc/").Replace(probe))
		v, e := c.Output()
		if (e == nil) != withMarker || withMarker && strings.TrimSpace(string(v)) != "MC7510-OpenWrt" {
			t.Fatal(string(v), e)
		}
	}
}
