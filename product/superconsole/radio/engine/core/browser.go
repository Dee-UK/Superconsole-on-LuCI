package core

import (
	"context"
	"errors"
	"fmt"
	"io"
	"path"
	"strconv"
	"strings"
	"time"
)

// Older Y5 firmware has neither a stat executable nor a BusyBox stat applet.
// Mount IDs also distinguish nested bind mounts; filenames stay shell-quoted.
const browserMetadata = `file_size() {
 if command -v stat >/dev/null 2>&1; then stat -c %s "$1"
 else LC_ALL=C ls -ldn "$1" | awk 'NR == 1 {print $5; exit}'
 fi
}
filesystem_id() {
 if command -v stat >/dev/null 2>&1; then stat -c %d "$1"; return; fi
 resolved=$(readlink -f "$1") || return 1
 best=0
 found=
 while read -r mid parent device base point rest; do
  point=$(printf '%b' "$point")
  case "$resolved/" in "${point%/}/"*)
   length=${#point}
   if [ "$length" -ge "$best" ]; then best=$length; found=$mid; fi ;;
  esac
 done < /proc/self/mountinfo
 [ -n "$found" ] || return 1
 printf '%s\n' "$found"
}
`

type PartitionMount struct {
	Device     string `json:"device"`
	Path       string `json:"path"`
	Filesystem string `json:"filesystem"`
}

const mountInventory = `set -e
while read -r source target fs rest; do
 source=$(printf '%b' "$source")
 encoded_target=$target
 target=$(printf '%b' "$target")
 dev=$(readlink -f "$source" 2>/dev/null || true)
case "$dev" in /dev/mtdblock*) dev=/dev/mtd${dev##*mtdblock} ;; esac
# Kernel /dev/root need not exist as a node. Match the mounted filesystem's
# device number against the partition nodes instead.
if [ "$source" = /dev/root ]; then
 number=$(awk -v target="$encoded_target" '$5 == target {print $3; exit}' /proc/self/mountinfo)
 for b in /sys/class/block/*; do
  [ -f "$b/partition" ] || continue
  node=/dev/${b##*/}
  [ -b "$node" ] || continue
  if [ "$(cat "$b/dev")" = "$number" ]; then dev=$node; break; fi
 done
fi
 # OpenWrt may mount the writable tail of a rootfs partition through loop0.
 case "$dev" in /dev/loop[0-9]*)
 backing=$(cat "/sys/class/block/${dev##*/}/loop/backing_file" 2>/dev/null || true)
 case "$backing" in /mmcblk[0-9]*p[0-9]*|/dev/mmcblk[0-9]*p[0-9]*)
  [ ! -f "/sys/class/block/${backing##*/}/partition" ] || dev=/dev/${backing##*/} ;;
 esac ;;
 esac
 case "$source" in
 ubi[0-9]*:*) unit=${source%%:*}; num=$(cat "/sys/class/ubi/$unit/mtd_num" 2>/dev/null || true); [ -z "$num" ] || dev=/dev/mtd$num ;;
 /dev/ubi[0-9]*_*) unit=${source##*/}; unit=${unit%%_*}; num=$(cat "/sys/class/ubi/$unit/mtd_num" 2>/dev/null || true); [ -z "$num" ] || dev=/dev/mtd$num ;;
 esac
 printf '%s\000%s\000%s\000' "${dev##*/}" "$target" "$fs"
done < /proc/mounts
`

func ListPartitionMounts(ctx context.Context, stream RemoteStream) ([]PartitionMount, error) {
	parts, e := ListPartitions(ctx, stream)
	if e != nil {
		return nil, e
	}
	allowed := map[string]bool{}
	for _, p := range parts {
		allowed[p.Device] = true
	}
	ctx, cancel := context.WithTimeout(ctx, 25*time.Second)
	defer cancel()
	var b boundedOutput
	if e = stream(ctx, mountInventory, &b); e != nil {
		return nil, e
	}
	fields := strings.Split(b.String(), "\x00")
	if fields[len(fields)-1] != "" || (len(fields)-1)%3 != 0 {
		return nil, errors.New("invalid mount inventory")
	}
	out := []PartitionMount{}
	for i := 0; i < len(fields)-1; i += 3 {
		if allowed[fields[i]] && strings.HasPrefix(fields[i+1], "/") {
			out = append(out, PartitionMount{fields[i], fields[i+1], fields[i+2]})
		}
	}
	return out, nil
}
func shellArgument(s string) string { return "'" + strings.ReplaceAll(s, "'", "'\"'\"'") + "'" }
func browserGuard(ctx context.Context, stream RemoteStream, m PartitionMount, relative string) (string, error) {
	if strings.ContainsRune(relative, 0) || strings.HasPrefix(relative, "/") || len(relative) > 4096 {
		return "", errors.New("invalid file path")
	}
	for _, part := range strings.Split(relative, "/") {
		if part == ".." {
			return "", errors.New("parent traversal is not allowed")
		}
	}
	mounts, e := ListPartitionMounts(ctx, stream)
	if e != nil {
		return "", e
	}
	found := false
	for _, v := range mounts {
		if v == m {
			found = true
			break
		}
	}
	if !found {
		return "", errors.New("partition is no longer mounted; reload the list")
	}
	// Resolve and confine paths and refuse symlinks or nested filesystems. No
	// mount/remount commands are issued, and no remote file is opened for writing.
	target := path.Join(m.Path, relative)
	return `set -e
` + browserMetadata + `
root=$(readlink -f ` + shellArgument(m.Path) + `)
[ -n "$root" ]
[ ! -L ` + shellArgument(target) + ` ]
target=$(readlink -f ` + shellArgument(target) + `)
[ -n "$target" ]
case "$target" in "$root"|"${root%/}"/*) ;; *) exit 1 ;; esac
[ "$(filesystem_id "$root")" = "$(filesystem_id "$target")" ]
`, nil
}

type FileEntry struct {
	Name string `json:"name"`
	Kind string `json:"kind"`
	Size int64  `json:"size"`
}

func BrowsePartition(ctx context.Context, stream RemoteStream, m PartitionMount, relative string) ([]FileEntry, error) {
	ctx, cancel := context.WithTimeout(ctx, 25*time.Second)
	defer cancel()
	guard, e := browserGuard(ctx, stream, m, relative)
	if e != nil {
		return nil, e
	}
	script := guard + `[ -d "$target" ]
for f in "$target"/* "$target"/.[!.]* "$target"/..?*; do
 [ -e "$f" ] || [ -L "$f" ] || continue
 kind=other
 if [ -L "$f" ]; then kind=link
 elif [ "$(filesystem_id "$f")" = "$(filesystem_id "$root")" ]; then
  if [ -d "$f" ]; then kind=directory; elif [ -f "$f" ]; then kind=file; fi
 fi
 printf '%s\000%s\000%s\000' "$kind" "$(file_size "$f")" "${f##*/}"
done
`
	var b boundedOutput
	if e = stream(ctx, script, &b); e != nil {
		return nil, e
	}
	return parseFileEntries(b.String())
}
func parseFileEntries(text string) ([]FileEntry, error) {
	f := strings.Split(text, "\x00")
	if f[len(f)-1] != "" || (len(f)-1)%3 != 0 {
		return nil, errors.New("invalid directory listing")
	}
	out := []FileEntry{}
	for i := 0; i < len(f)-1; i += 3 {
		size, e := strconv.ParseInt(f[i+1], 10, 64)
		if e != nil || size < 0 || f[i+2] == "" || strings.Contains(f[i+2], "/") || f[i+2] == ".." || f[i+2] == "." {
			return nil, errors.New("invalid directory entry")
		}
		out = append(out, FileEntry{f[i+2], f[i], size})
	}
	return out, nil
}
func ReadPartitionFile(ctx context.Context, stream RemoteStream, m PartitionMount, relative string, size int64, out io.Writer) error {
	guard, e := browserGuard(ctx, stream, m, relative)
	if e != nil {
		return e
	}
	if size < 0 {
		return errors.New("invalid file size")
	}
	w := &imageWriter{dst: out, limit: size, last: time.Now(), log: func(string, ...any) {}}
	script := guard + fmt.Sprintf("[ -f \"$target\" ]\n[ \"$(file_size \"$target\")\" = %d ]\ncat \"$target\"\n", size)
	if e = stream(ctx, script, w); e != nil {
		return e
	}
	if w.n != size {
		return errors.New("file changed or download was incomplete")
	}
	return nil
}
