#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Board UBI image with a static 'rootfs' volume and a fixed-size dynamic 'rootfs_data'.
# One definition, used by the OpenWrt image recipe (targets/mt6890/image/Makefile) and by
# board container assembly from an admitted root (build-platform/recipes/board-assemble-ubi.sh).
#
#   ubi-static-rootfs.sh UBINIZE ROOTFS OUT PEB PAGE ALIGN MAX_ROOT SEQ PART_BYTES RESERVE INTERNAL
#
# A static volume's size is exactly the bytes written to it, and ubiblock exposes a volume
# in whole 512-byte sectors, dropping any tail. OpenWrt builds its SquashFS with -nopad, so
# an unpadded static volume loses the end of the filesystem and the kernel refuses to mount
# it (E5 candidate 2, 29 Nov: 8,823,994 bytes, the last 186 hidden, mount EINVAL). The root
# is therefore padded with zeros to ALIGN (the NAND page, 4096: SquashFS's own default
# padding, and the alignment of persistent94's root), which is a whole number of sectors.
# The volume's UBI data CRCs, which the bootstrap requires, cover the padded bytes.
#
# The layout is fixed in the image: rootfs_data gets every PEB of the partition except the
# UBI internal volumes (INTERNAL: layout x2, wear-levelling and EBA reserves) and the
# bad-PEB reserve the cohort kernel requires (RESERVE; CONFIG_MTD_UBI_BEB_LIMIT over the
# NAND device), and carries no autoresize flag. With autoresize, the first read-write attach
# sizes the volume with that kernel's own reserve: the stock control kernel used for
# installation reserves 8, leaving alpha.2 short of its 80 (candidate 2, 29 Nov).
set -eu
[ "$#" = 11 ] || { echo "usage: $0 UBINIZE ROOTFS OUT PEB PAGE ALIGN MAX_ROOT SEQ PART_BYTES RESERVE INTERNAL" >&2; exit 2; }
UBINIZE=$1 ROOTFS=$2 OUT=$3 PEB=$4 PAGE=$5 ALIGN=$6 MAX=$7 SEQ=$8 PART=$9 RESERVE=${10} INTERNAL=${11}
size=$(stat -c %s "$ROOTFS")
[ "$size" -gt 0 ] || { echo "ubi-static-rootfs: empty root $ROOTFS" >&2; exit 1; }
[ $((ALIGN % 512)) = 0 ] && [ $((PAGE % ALIGN)) = 0 ] || { echo "ubi-static-rootfs: alignment $ALIGN must be a sector multiple dividing the page $PAGE" >&2; exit 1; }
padded=$(( (size + ALIGN - 1) / ALIGN * ALIGN ))
[ "$padded" -le "$MAX" ] || { echo "ubi-static-rootfs: padded root $padded exceeds $MAX" >&2; exit 1; }
LEB=$((PEB - 2 * PAGE))
root_lebs=$(( (padded + LEB - 1) / LEB ))
data_lebs=$(( PART / PEB - INTERNAL - RESERVE - root_lebs ))
[ "$data_lebs" -gt 0 ] || { echo "ubi-static-rootfs: no room for rootfs_data" >&2; exit 1; }
cp "$ROOTFS" "$OUT.static-rootfs"
truncate -s "$padded" "$OUT.static-rootfs"
printf '[rootfs]\nmode=ubi\nimage=%s\nvol_id=0\nvol_type=static\nvol_name=rootfs\n[rootfs_data]\nmode=ubi\nvol_id=1\nvol_type=dynamic\nvol_name=rootfs_data\nvol_size=%s\n' \
	"$OUT.static-rootfs" "$((data_lebs * LEB))" > "$OUT.ubinize.cfg"
"$UBINIZE" -o "$OUT" -p "$PEB" -m "$PAGE" -Q "$SEQ" "$OUT.ubinize.cfg"
rm -f "$OUT.static-rootfs" "$OUT.ubinize.cfg"
echo "ubi-static-rootfs: root $size bytes, static volume $padded bytes (+$((padded - size)) zero, align $ALIGN); PEBs: rootfs $root_lebs, rootfs_data $data_lebs, internal $INTERNAL, bad-PEB reserve $RESERVE of $((PART / PEB))"
