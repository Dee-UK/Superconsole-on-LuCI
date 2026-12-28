package core

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"time"
)

// BackupSource captures connection settings so a profile switch cannot redirect
// an in-progress backup. Stream must keep stderr separate from binary stdout.
type BackupSource interface{ BackupStream() (RemoteStream, error) }
type RemoteStream func(context.Context, string, io.Writer) error

type Partition struct {
	Device string `json:"device"`
	Name   string `json:"name"`
	Size   int64  `json:"size"`
	Kind   string `json:"kind"`
}

// sysfs reports block sizes in 512-byte sectors, even on 4K-sector devices.
// Whole disks, synthetic mappings and RPMB are intentionally excluded. MTD
// images contain the kernel's normal data view, not NAND OOB/ECC metadata.
const partitionInventory = `set -e
[ "$(id -u)" = 0 ] || { echo 'Root SSH access is required' >&2; exit 1; }
for p in /sys/class/block/*; do
 [ -e "$p" ] || continue
 d=${p##*/}
 case "$d" in mmcblk*boot0|mmcblk*boot1) ;; *) [ -f "$p/partition" ] || continue ;; esac
 [ -b "/dev/$d" ] || continue
 n=$(sed -n 's/^PARTNAME=//p' "$p/uevent")
 printf 'block\t%s\t%s\t%s\n' "$d" "$(cat "$p/size")" "$n"
done
for p in /sys/class/mtd/mtd[0-9]*; do
 [ -e "$p" ] || continue
 d=${p##*/}
 case "$d" in *ro) continue ;; esac
 [ -c "/dev/$d" ] || continue
 printf 'mtd\t%s\t%s\t%s\n' "$d" "$(cat "$p/size")" "$(cat "$p/name")"
done
`

var blockName = regexp.MustCompile(`^(mmcblk[0-9]+(p[0-9]+|boot[01])|sd[a-z]+[0-9]+|nvme[0-9]+n[0-9]+p[0-9]+)$`)
var deviceOrder = regexp.MustCompile(`^(.*?)([0-9]+)$`)
var mtdName = regexp.MustCompile(`^mtd[0-9]+$`)

// Limit inventory output; partition images use a separate streaming writer.
type boundedOutput struct{ bytes.Buffer }

func (b *boundedOutput) Write(p []byte) (int, error) {
	if b.Len()+len(p) > 1<<20 {
		return 0, errors.New("partition inventory too large")
	}
	return b.Buffer.Write(p)
}
func ListPartitions(ctx context.Context, stream RemoteStream) ([]Partition, error) {
	ctx, cancel := context.WithTimeout(ctx, 25*time.Second)
	defer cancel()
	var b boundedOutput
	if err := stream(ctx, partitionInventory, &b); err != nil {
		return nil, err
	}
	return parsePartitions(b.String())
}
func parsePartitions(text string) ([]Partition, error) {
	out := []Partition{}
	seen := map[string]bool{}
	for _, line := range strings.Split(strings.TrimSpace(text), "\n") {
		if line == "" {
			continue
		}
		f := strings.SplitN(line, "\t", 4)
		if len(f) < 3 || len(out) >= 512 {
			return nil, errors.New("invalid partition inventory")
		}
		kind, dev := f[0], f[1]
		if !(kind == "block" && blockName.MatchString(dev) || kind == "mtd" && mtdName.MatchString(dev)) || seen[dev] {
			return nil, errors.New("unsupported or duplicate partition device")
		}
		size, err := strconv.ParseInt(f[2], 10, 64)
		if err != nil || size <= 0 || size > 1<<50 {
			return nil, errors.New("invalid partition size")
		}
		if kind == "block" {
			size *= 512
		}
		name := dev
		if len(f) == 4 && f[3] != "" {
			name = f[3]
		}
		out = append(out, Partition{Device: dev, Name: name, Size: size, Kind: kind})
		seen[dev] = true
	}
	if len(out) == 0 {
		return nil, errors.New("no supported partitions found")
	}
	sort.Slice(out, func(i, j int) bool {
		a, b := deviceOrder.FindStringSubmatch(out[i].Device), deviceOrder.FindStringSubmatch(out[j].Device)
		if len(a) == 3 && len(b) == 3 && a[1] == b[1] {
			x, _ := strconv.Atoi(a[2])
			y, _ := strconv.Atoi(b[2])
			return x < y
		}
		return out[i].Device < out[j].Device
	})
	return out, nil
}

type BackupImage struct {
	Partition
	File     string `json:"file"`
	Bytes    int64  `json:"bytes"`
	SHA256   string `json:"sha256,omitempty"`
	Complete bool   `json:"complete"`
	Error    string `json:"error,omitempty"`
}
type BackupManifest struct {
	Modem    string        `json:"modem"`
	Started  time.Time     `json:"started"`
	Finished time.Time     `json:"finished"`
	Complete bool          `json:"complete"`
	Note     string        `json:"note"`
	Images   []BackupImage `json:"images"`
	Error    string        `json:"error,omitempty"`
}
type imageWriter struct {
	dst      io.Writer
	n, limit int64
	last     time.Time
	log      func(string, ...any)
}

func (w *imageWriter) Write(p []byte) (int, error) {
	if int64(len(p)) > w.limit-w.n {
		return 0, errors.New("partition returned more bytes than its reported size")
	}
	n, e := w.dst.Write(p)
	w.n += int64(n)
	if time.Since(w.last) >= 5*time.Second {
		w.log("  %.1f / %.1f MiB", float64(w.n)/(1<<20), float64(w.limit)/(1<<20))
		w.last = time.Now()
	}
	return n, e
}

// BackupPartitions writes exclusively to local files. An interrupted image keeps
// its .partial suffix and the manifest never marks it complete.
func BackupPartitions(ctx context.Context, stream RemoteStream, dir, modem string, parts []Partition, log func(string, ...any)) (err error) {
	if len(parts) == 0 {
		return errors.New("select at least one partition")
	}
	if log == nil {
		log = func(string, ...any) {}
	}
	if err = os.Mkdir(dir, 0700); err != nil {
		return err
	}
	m := BackupManifest{Modem: modem, Started: time.Now().UTC(), Note: "Live read; writable partitions are not an atomic snapshot. Full means all listed partitions, not a whole-disk image. MTD images exclude NAND OOB/ECC. Contains private device and SIM data."}
	save := func() error {
		b, e := json.MarshalIndent(m, "", "  ")
		if e != nil {
			return e
		}
		return os.WriteFile(filepath.Join(dir, "manifest.json"), append(b, '\n'), 0600)
	}
	defer func() {
		m.Finished = time.Now().UTC()
		m.Complete = err == nil
		if err != nil {
			m.Error = err.Error()
		}
		if e := save(); err == nil {
			err = e
		}
	}()
	seen := map[string]bool{}
	for _, p := range parts {
		if !(p.Kind == "block" && blockName.MatchString(p.Device) || p.Kind == "mtd" && mtdName.MatchString(p.Device)) || seen[p.Device] || p.Size <= 0 {
			return errors.New("invalid partition selection")
		}
		seen[p.Device] = true
		if err = ctx.Err(); err != nil {
			return err
		}
		// Re-check inventory before every image, refusing changed device sizes/names.
		current, e := ListPartitions(ctx, stream)
		if e != nil {
			return e
		}
		found := false
		for _, q := range current {
			if q == p {
				found = true
				break
			}
		}
		if !found {
			return fmt.Errorf("partition %s changed; reload the list", p.Device)
		}
		log("Backing up %s (%s), %.1f MiB", p.Name, p.Device, float64(p.Size)/(1<<20))
		image := BackupImage{Partition: p, File: p.Device + ".img.partial"}
		m.Images = append(m.Images, image)
		idx := len(m.Images) - 1
		if err = save(); err != nil {
			return err
		}
		f, e := os.OpenFile(filepath.Join(dir, image.File), os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
		if e != nil {
			return e
		}
		hash := sha256.New()
		w := &imageWriter{dst: io.MultiWriter(f, hash), limit: p.Size, last: time.Now(), log: log}
		// Device names are constrained above; no user-provided shell arguments.
		e = stream(ctx, "cat /dev/"+p.Device, w)
		if e == nil && w.n != p.Size {
			e = fmt.Errorf("short read: received %d of %d bytes", w.n, p.Size)
		}
		if e == nil {
			e = f.Sync()
		}
		ce := f.Close()
		if e == nil {
			e = ce
		}
		m.Images[idx].Bytes = w.n
		if e != nil {
			m.Images[idx].Error = e.Error()
			return fmt.Errorf("%s: %w", p.Device, e)
		}
		name := p.Device + ".img"
		if e = os.Rename(filepath.Join(dir, image.File), filepath.Join(dir, name)); e != nil {
			return e
		}
		m.Images[idx].File = name
		m.Images[idx].Complete = true
		m.Images[idx].SHA256 = hex.EncodeToString(hash.Sum(nil))
		if err = save(); err != nil {
			return err
		}
		log("Saved %s; SHA-256 %s", name, m.Images[idx].SHA256)
	}
	return nil
}

// SSHDiagnostic keeps a small stderr tail separate from binary image bytes.
type SSHDiagnostic struct{ text []byte }

func (b *SSHDiagnostic) Write(p []byte) (int, error) {
	n := len(p)
	b.text = append(b.text, p...)
	if len(b.text) > 8192 {
		b.text = b.text[len(b.text)-8192:]
	}
	return n, nil
}
func (b *SSHDiagnostic) String() string { return strings.TrimSpace(string(b.text)) }
