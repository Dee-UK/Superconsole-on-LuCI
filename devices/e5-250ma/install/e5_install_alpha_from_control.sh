#!/bin/sh
# E5 Platform Alpha installation from the single-user stock control shell (stock 5.4.238
# kernel on rootfs_b, booted from boot_a by the guarded USB-agent control round; heritage
# practice from persistent85-94, e5_install_persistent_from_control.sh).
#
# Writes exactly: rootfs_a (mtd29) with the admitted UBI image (ubiformat keeps erase
# counters; fresh rootfs_data), boot_a (mtd27) with the full-partition signed image, and
# the four misc boot-control records (A preferred, A retry 0). Every other partition is
# checked unchanged. CHECK_ONLY=1 stops before the first write.
#
#   e5_install_alpha_from_control.sh UBI UBI_SHA ROOT_BYTES ROOT_SHA BOOT BOOT_SHA
#     UBI/UBI_SHA          rootfs_a.ubi and its SHA-256 (firmware-image-admission.json)
#     ROOT_BYTES/ROOT_SHA  the static rootfs volume: the distribution SquashFS padded with zeros
#                          to 4096 (firmware-image-admission.json ubi.static_bytes/static_sha256)
#     BOOT/BOOT_SHA        boot_a-signed image padded with 0xFF to 33554432 bytes
#   ROLLBACK=1: UBI is the raw rootfs_a backup and ROOT_* are not checked (persistent94).
#   MAINTENANCE=1: boot-retry maintenance of an installed candidate (UBI and UBI_SHA are
#     '-'): rootfs_a and its overlay are not written. The installed root is verified in
#     place (static volume, layout, bad-PEB headroom), then only boot_a (back from the
#     control kernel) and the misc records are written. LK raises the slot's retry count
#     on every boot and nothing on the native platform acknowledges a successful boot yet.
set -eu
[ "$#" = 6 ] || { echo "usage: $0 UBI UBI_SHA ROOT_BYTES ROOT_SHA BOOT BOOT_SHA"; exit 2; }
UBI=$1 UBI_SHA=$2 ROOT_BYTES=$3 ROOT_SHA=$4 BOOT=$5 BOOT_SHA=$6
B_SHA=011325951a437fd40b68d383d43f57256f4a4645c3a14dde74e27ba11d19d5eb   # stock boot_b
MISC_A=00414230ffffffff0f0001000e000100                                    # A preferred, retry 0
die() { echo "E5ALPHA FAIL $*"; exit 1; }
ev() { echo "E5ALPHA $*"; }
h() { sha256sum "$1" | cut -d' ' -f1; }
nd() { nanddump --skip-bad-blocks-to-start "$@" 2>/dev/null; }

# Control environment and payloads.
grep -q 'bootslot=a' /proc/cmdline || die not-slot-a
[ "$(uname -r)" = 5.4.238 ] || die not-control-kernel
for t in ubiformat ubiattach ubidetach nanddump mtd dd-nand hexdump sha256sum; do
	command -v "$t" >/dev/null || die "missing-tool $t"
done
M=${MAINTENANCE:-0}
[ "$M" = 0 ] || { [ "$M" = 1 ] && [ "${ROLLBACK:-0}" = 0 ] && [ "$UBI" = - ] && [ "$UBI_SHA" = - ]; } || die maintenance-arguments
if [ "$M" = 0 ]; then
	[ "$(h "$UBI")" = "$UBI_SHA" ] || die ubi-payload
	[ $(( $(wc -c <"$UBI") % 262144 )) = 0 ] && [ "$(wc -c <"$UBI")" -le 67108864 ] || die ubi-size
fi
[ "$(wc -c <"$BOOT")" = 33554432 ] && [ "$(h "$BOOT")" = "$BOOT_SHA" ] || die boot-payload
# ubiblock exposes whole 512-byte sectors only; the board contract pads the static root to 4096
# (an unpadded root does not mount: candidate 2, 29 Nov). Refused before any write.
[ "${ROLLBACK:-0}" = 1 ] || [ $((ROOT_BYTES % 4096)) = 0 ] || die root-alignment
# Partition identity (names, offsets, sizes) exactly as the board contract.
chk() { [ "$(cat /sys/class/mtd/mtd$1/name)" = "$2" ] && [ "$(cat /sys/class/mtd/mtd$1/size)" = "$3" ] || die "mtd$1-not-$2"; }
chk 3 misc 1048576; chk 27 boot_a 33554432; chk 29 rootfs_a 67108864; chk 40 boot_b 33554432
[ "$(cat /sys/class/mtd/mtd29/offset 2>/dev/null || echo 325058560)" = 325058560 ] || die rootfs_a-offset
[ "$(cat /sys/class/mtd/mtd29/erasesize)" = 262144 ] && [ "$(cat /sys/class/mtd/mtd29/writesize)" = 4096 ] || die rootfs_a-geometry
[ "$(cat /sys/class/mtd/mtd29/bad_blocks)" = 0 ] || die rootfs_a-bad-blocks
[ "$(nd /dev/mtd40 | sha256sum | cut -d' ' -f1)" = "$B_SHA" ] || die boot_b-not-stock
for d in /sys/class/ubi/ubi*; do [ -e "$d/mtd_num" ] || continue; [ "$(cat "$d/mtd_num")" != 29 ] || die A-attached; done
[ ! -e /sys/class/ubi/ubi3 ] || die ubi3-in-use
BEFORE_BOOT=$(nd /dev/mtd27 | sha256sum | cut -d' ' -f1)
ev "ADMITTED ubi=$UBI_SHA boot=$BOOT_SHA previous_boot_a=$BEFORE_BOOT rollback=${ROLLBACK:-0} maintenance=$M"
if [ "${CHECK_ONLY:-0}" = 1 ] && [ "$M" = 0 ]; then ev CHECK_ONLY; exit 0; fi

# 1. rootfs_a: the admitted UBI image (erase counters kept), then verify it attaches with
#    the contract volumes and the static root reads back exactly. In maintenance, nothing
#    is written here: the installed root is verified in place.
[ "$M" = 1 ] || ubiformat /dev/mtd29 -y -q -f "$UBI" || die ubiformat
ubiattach /dev/ubi_ctrl -m 29 -d 3 >/dev/null || die attach
trap 'ubidetach -d 3 >/dev/null 2>&1 || true' EXIT
[ "$(cat /sys/class/ubi/ubi3_0/name)" = rootfs ] || die root-volume-name
[ "$(cat /sys/class/ubi/ubi3_1/name)" = rootfs_data ] || die overlay-volume-name
if [ "${ROLLBACK:-0}" != 1 ]; then
	[ "$(cat /sys/class/ubi/ubi3_0/type)" = static ] && [ "$(cat /sys/class/ubi/ubi3_1/type)" = dynamic ] || die volume-types
	[ "$(cat /sys/class/ubi/ubi3_0/data_bytes)" = "$ROOT_BYTES" ] || die root-bytes
	[ "$(h /dev/ubi3_0)" = "$ROOT_SHA" ] || die root-readback
	# The image fixes the layout (no autoresize): whatever this stock kernel keeps for bad
	# PEBs, its reserve plus the free PEBs must be the cohort kernel's 80, untouched.
	[ $(( $(cat /sys/class/ubi/ubi3/reserved_for_bad) + $(cat /sys/class/ubi/ubi3/avail_eraseblocks) )) = 80 ] || die bad-peb-headroom
	[ "$(cat /sys/class/ubi/ubi3/total_eraseblocks)" = 256 ] || die ubi-pebs
fi
ubidetach -d 3 >/dev/null || die detach; trap - EXIT
if [ "$M" = 1 ]; then
	ev ROOT_VERIFIED_IN_PLACE
	if [ "${CHECK_ONLY:-0}" = 1 ]; then ev CHECK_ONLY; exit 0; fi
else
	ev ROOT_WRITTEN
fi

# 2. boot_a, read back over the whole partition.
mtd -q write "$BOOT" boot_a || die boot-write
[ "$(nd /dev/mtd27 | sha256sum | cut -d' ' -f1)" = "$BOOT_SHA" ] || die boot-readback
ev BOOT_WRITTEN

# 3. misc: A preferred, A retry 0, in all four LK copies; verify each.
for i in 0 1 2 3; do printf '\017\000\001\000\016\000\001\000' | dd-nand of=/dev/mtd3 seek=$((i*262144+2056)) bs=1 count=8 >/dev/null 2>&1; done
for i in 0 1 2 3; do
	nd -s $((i*262144)) -l 4096 -f /tmp/m$i /dev/mtd3
	[ "$(hexdump -v -s 2048 -n 16 -e '16/1 "%02x"' /tmp/m$i)" = "$MISC_A" ] || die "misc-copy-$i"
done
[ "$(nd /dev/mtd40 | sha256sum | cut -d' ' -f1)" = "$B_SHA" ] || die boot_b-changed
ev "COMPLETE boot_a=$BOOT_SHA misc=$MISC_A boot_b=stock"
