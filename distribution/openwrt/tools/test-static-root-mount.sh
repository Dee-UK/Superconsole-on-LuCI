#!/bin/sh
# Kernel mount-path check of a board UBI image's static root (qualification aid; needs root
# for losetup/mount, so it runs in the build VM directly, not inside a build sandbox).
#
#   test-static-root-mount.sh rootfs_a.ubi [SECTOR]
#
# Extracts the static 'rootfs' volume (data CRCs verified by check-firmware-image.py's
# reader), keeps only the bytes ubiblock exposes (whole SECTOR units, default 512), attaches
# them read-only to a loop device and mounts them with the running kernel's SquashFS, then
# reads every regular file. Prints one JSON line; exit 0 only if the mount and full read
# succeed. It does not exercise UBI or ubiblock themselves (no nandsim in the build VM);
# the sector truncation is exactly what ubiblock applies (drivers/mtd/ubi/block.c).
set -eu
UBI=$1 SECTOR=${2:-512}
H=$(cd "$(dirname "$0")" && pwd)
W=$(mktemp -d)
cleanup() { umount "$W/mnt" 2>/dev/null || true; [ -n "${LOOP:-}" ] && losetup -d "$LOOP" 2>/dev/null || true; rm -rf "$W"; }
trap cleanup EXIT
python3 -I - "$H/check-firmware-image.py" "$UBI" "$W/static" "$SECTOR" <<'PY'
import importlib.util, sys
s = importlib.util.spec_from_file_location('c', sys.argv[1]); c = importlib.util.module_from_spec(s); s.loader.exec_module(c)
f = []
_, static = c.check_ubi(open(sys.argv[2], 'rb').read(), 262144, 4096, 1 << 40, 1 << 40,
                        [{'id': 0, 'name': 'rootfs', 'type': 'static'},
                         {'id': 1, 'name': 'rootfs_data', 'type': 'dynamic', 'autoresize': False}], f)
assert static is not None and not f, f
n = len(static) // int(sys.argv[4]) * int(sys.argv[4])
open(sys.argv[3], 'wb').write(static[:n])
open(sys.argv[3] + '.bytes', 'w').write('%d %d\n' % (len(static), n))
PY
read -r STATIC VISIBLE < "$W/static.bytes"
mkdir "$W/mnt"
LOOP=$(losetup -r -f --show "$W/static")
DEV=$(( $(blockdev --getsz "$LOOP") * 512 ))
if mount -t squashfs -o ro "$LOOP" "$W/mnt" 2> "$W/mount.err"; then
	FILES=$(find "$W/mnt" -xdev -type f | wc -l)
	if find "$W/mnt" -xdev -type f -exec cat {} + > /dev/null 2> "$W/read.err"; then READ=true; else READ=false; fi
	ENTRIES=$(find "$W/mnt" -xdev | wc -l)
	printf '{"static_bytes":%s,"block_visible_bytes":%s,"device_bytes":%s,"mounted":true,"entries":%s,"files":%s,"all_files_read":%s,"kernel":"%s"}\n' \
		"$STATIC" "$VISIBLE" "$DEV" "$ENTRIES" "$FILES" "$READ" "$(uname -r)"
	[ "$READ" = true ]
else
	printf '{"static_bytes":%s,"block_visible_bytes":%s,"device_bytes":%s,"mounted":false,"error":"%s","kernel":"%s"}\n' \
		"$STATIC" "$VISIBLE" "$DEV" "$(tr -d '"\n' < "$W/mount.err")" "$(uname -r)"
	exit 1
fi
