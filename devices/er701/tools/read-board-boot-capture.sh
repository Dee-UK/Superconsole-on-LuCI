#!/bin/sh
# ER701 read-only board/boot capture (ER701-BOARD-CAPTURE.md).
#
# Reads the runtime DT, the storage layout and the boot/DTB partitions in place and
# writes copies plus SHA-256 hashes under a single output directory in RAM.
# It never writes to a partition, MTD/UBI/block device, sysfs or procfs, never loads
# modules, never touches the modem and never reboots or switches slots.
#
#   private/   raw copies and unredacted text. Private unit evidence: keep off
#              GitHub, issues and chat; move it only through the approved channel.
#   SUMMARY.tsv  hashes, sizes, names and redacted identifiers only. Safe to share.
#
# Usage: sh read-board-boot-capture.sh [output-dir]
set -u
umask 077

OUT=${1:-/tmp/er701-board-capture-$(date -u +%Y%m%dT%H%M%SZ)}
PRIV="$OUT/private"
SUM="$OUT/SUMMARY.tsv"
HIST_BOOT=db80a63359b9292c79f58b87f3b3acb2137b5d008c993df7bf0e25c51a57d127
HIST_DT=7263eef8c798833c2083dab1a06f7c78b8ef059b845af7f8f6f44d6ebe7541b2
# Partitions copied in full: boot images and device trees only, by label.
WANT='^(boot|boot_[ab]|boot[ab]|dtb|dtb_[ab]|dtbo|dtbo_[ab])$'

case "$OUT" in /tmp/*|/var/tmp/*) ;; *) echo "refusing: output must be under /tmp" >&2; exit 2;; esac
[ -e "$OUT" ] && { echo "refusing: $OUT already exists" >&2; exit 2; }
command -v sha256sum >/dev/null || { echo "sha256sum missing" >&2; exit 2; }
mkdir -p "$PRIV" || exit 2

row() { printf '%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$4" "$5" >> "$SUM"; }
hash() { sha256sum "$1" | cut -d' ' -f1; }
size() { wc -c < "$1" | tr -d ' '; }
match() { case "$1" in "$HIST_BOOT") echo historical-stock-boot;; "$HIST_DT") echo historical-dt;; *) echo no-historical-match;; esac; }
tmpfree_kb() { df -k "$OUT" | awk 'NR==2 {print $4}'; }

printf 'kind\tname\tbytes\tsha256\tnote\n' > "$SUM"
row meta capture-tool 0 - "read-board-boot-capture.sh v3"
row meta kernel-release 0 - "$(uname -r)"
row meta utc-time 0 - "$(date -u +%Y-%m-%dT%H:%M:%SZ)"

# Text inventory: raw copies stay private; layout facts go to the summary.
for f in /proc/cmdline /proc/mtd /proc/partitions /proc/mounts /proc/device-tree/model /proc/device-tree/compatible; do
	[ -r "$f" ] && tr '\000' ' ' < "$f" > "$PRIV/$(echo "$f" | tr '/' '_' | sed 's/^_//')" 2>/dev/null
done
df -k > "$PRIV/df.txt" 2>/dev/null
command -v ubinfo >/dev/null && ubinfo -a > "$PRIV/ubinfo.txt" 2>&1
for d in /sys/class/block/*; do
	[ -r "$d/uevent" ] || continue
	n=$(grep -s '^PARTNAME=' "$d/uevent" | cut -d= -f2)
	s=$(cat "$d/size" 2>/dev/null)
	printf '%s\t%s\t%s\n' "${d##*/}" "${n:--}" "${s:-?}" >> "$PRIV/block-partitions.tsv"
done
[ -r /proc/device-tree/compatible ] && row meta dt-compatible 0 - "$(tr '\000' ' ' < /proc/device-tree/compatible)"
if [ -r /proc/cmdline ]; then
	# Keep parameter names and partition/slot hints; redact anything that looks like identity.
	red=$(tr ' ' '\n' < /proc/cmdline | awk -F= 'BEGIN { ORS = " " }
		{ k = tolower($1); sub(/^androidboot\./, "", k)
		  if (NF > 1 && k ~ /(serial|mac|ethaddr|imei|^sn$|uid|hwid|imsi|iccid)/) print $1 "=<redacted>"; else print $0 }')
	row meta cmdline-redacted 0 - "$red"
fi
if [ -r /proc/mtd ]; then
	sed 1d /proc/mtd | while read -r dev sz er name; do
		row mtd "$(echo "$name" | tr -d '"')" "$((0x$sz))" - "${dev%:} erase=0x$er"
	done
fi
[ -s "$PRIV/block-partitions.tsv" ] && while read -r b n s; do
	[ "$n" = - ] && continue
	case "$s" in ''|*[!0-9]*) continue;; esac
	row block "$n" "$((s * 512))" - "$b"
done < "$PRIV/block-partitions.tsv"

# Runtime power-domain and pinmux state (principal request 3 Dec 2026).
# v2 read debugfs clk/regulator/gpio summaries and crashed the unit repeatedly (likely a
# clock-register read in a gated domain). v3 never reads clk, regulator or gpio debugfs.
# The remaining debugfs reads are software state only and are OFF unless
# ER701_CAPTURE_DEBUGFS=1 is set; debugfs is never mounted by this tool.
PROV="$PRIV/provider"; mkdir -p "$PROV"
DBG=/sys/kernel/debug
if [ "${ER701_CAPTURE_DEBUGFS:-0}" = 1 ] && grep -q " $DBG debugfs " /proc/mounts 2>/dev/null; then
	[ -r "$DBG/pm_genpd/pm_genpd_summary" ] && cat "$DBG/pm_genpd/pm_genpd_summary" > "$PROV/debugfs-pm_genpd_summary.txt" 2>/dev/null
	for d in "$DBG"/pinctrl/*/; do
		[ -r "${d}pinmux-pins" ] && cat "${d}pinmux-pins" > "$PROV/pinmux-$(basename "$d").txt" 2>/dev/null
	done
	row meta debugfs 0 - "opt-in: pm_genpd_summary and pinmux-pins only"
else
	row meta debugfs 0 - "skipped (default; set ER701_CAPTURE_DEBUGFS=1 to read genpd/pinmux software state)"
fi
for d in /sys/class/remoteproc/*; do
	[ -d "$d" ] && printf '%s\t%s\t%s\n' "${d##*/}" "$(cat "$d/name" 2>/dev/null)" "$(cat "$d/state" 2>/dev/null)" >> "$PROV/remoteproc.tsv"
done
for d in /sys/devices/platform/*; do
	[ -r "$d/power/runtime_status" ] && printf '%s\t%s\t%s\n' "${d##*/}" "$(cat "$d/power/runtime_status" 2>/dev/null)" "$(readlink "$d/driver" 2>/dev/null | sed 's#.*/##')" >> "$PROV/platform-runtime-pm.tsv"
done
[ -d /proc/device-tree/reserved-memory ] && ls /proc/device-tree/reserved-memory > "$PROV/reserved-memory-nodes.txt" 2>/dev/null
dmesg > "$PROV/dmesg.txt" 2>/dev/null
for f in "$PROV"/*; do [ -s "$f" ] && row provider "${f##*/}" "$(size "$f")" "$(hash "$f")" private; done

# Runtime device tree.
if [ -r /sys/firmware/fdt ]; then
	cat /sys/firmware/fdt > "$PRIV/runtime.dtb"
	h=$(hash "$PRIV/runtime.dtb"); row dt runtime-fdt "$(size "$PRIV/runtime.dtb")" "$h" "$(match "$h")"
else
	row dt runtime-fdt 0 - unavailable
fi

# Boot/DTB partitions, read in place.
copy() { # label source-device
	label=$1 src=$2 dst="$PRIV/part-$1.img"
	need=$(( $3 / 1024 + 1024 ))
	if [ "$(tmpfree_kb)" -lt "$need" ]; then row part "$label" "$3" - "skipped: not enough /tmp space"; return; fi
	if dd if="$src" of="$dst" bs=65536 2>"$PRIV/dd-$label.err"; then
		h=$(hash "$dst"); row part "$label" "$(size "$dst")" "$h" "$(match "$h") from=${src##*/}"
		magic=$(dd if="$dst" bs=8 count=1 2>/dev/null | tr -cd '[:print:]')
		[ -n "$magic" ] && row part-magic "$label" 8 - "$magic"
	else
		row part "$label" "$3" - "read error (see private/dd-$label.err) from=${src##*/}"
	fi
}
if [ -r /proc/mtd ]; then
	sed 1d /proc/mtd | while read -r dev sz er name; do
		name=$(echo "$name" | tr -d '"'); dev=${dev%:}
		echo "$name" | grep -Eq "$WANT" || continue
		src=/dev/${dev}ro; [ -e "$src" ] || src=/dev/$dev
		copy "$name" "$src" "$((0x$sz))"
	done
fi
[ -s "$PRIV/block-partitions.tsv" ] && while read -r b n s; do
	echo "$n" | grep -Eq "$WANT" || continue
	case "$s" in ''|*[!0-9]*) continue;; esac
	copy "$n" "/dev/$b" "$((s * 512))"
done < "$PRIV/block-partitions.tsv"

(cd "$PRIV" && find . -type f | sort | xargs sha256sum > ../private.SHA256SUMS) 2>/dev/null
row meta private-manifest 0 "$(hash "$OUT/private.SHA256SUMS")" "private.SHA256SUMS"
echo "done: $OUT"
echo "share only: $SUM"
echo "keep private: $PRIV and $OUT/private.SHA256SUMS"
