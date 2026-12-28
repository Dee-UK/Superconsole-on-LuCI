#!/bin/sh
# ER701 read-only Wi-Fi factory-record locator (input 3 of ER701-ENGINEERING-START.md).
#
# Finds where this unit keeps its RTL8189ES factory calibration/identity records
# without copying or printing their values. For each candidate factory partition it
# reads the block device in place, hashes it, and counts calibration markers (Realtek
# HW_* keys, stock set_mib field names, ER701CAL profiles, 28-hex-digit channel arrays,
# MAC-like strings). It also lists heritage filesystem files that contain the same
# markers and the names of the loaded Wi-Fi module's parameters.
#
# Never writes a partition, never reads modem NV/protect partitions, never loads or
# unloads modules, never touches the radio, never reboots. Copies nothing to /tmp
# except text: partition contents are only streamed through sha256sum and a marker
# counter. Run over the Ethernet management link.
#
#   SUMMARY.tsv   partition names, sizes, hashes and marker COUNTS only: review, then share
#   private/      module parameter values and matching file paths/hashes: keep private
#
# Usage: sh read-factory-records.sh [output-dir]
set -u
umask 077
OUT=${1:-/tmp/er701-factory-records-$(date -u +%Y%m%dT%H%M%SZ)}
PRIV="$OUT/private"; SUM="$OUT/SUMMARY.tsv"
case "$OUT" in /tmp/*) ;; *) echo "refusing: output must be under /tmp" >&2; exit 2;; esac
[ -e "$OUT" ] && { echo "refusing: $OUT exists" >&2; exit 2; }
mkdir -p "$PRIV" || exit 2

# Candidate factory/config partitions. Modem calibration (nvram, nvdata, protect1/2,
# md1*) and boot/root images are deliberately excluded.
CAND='proinfo oem_para oem_nv cust_para oem_data oem_info user_data wlan_a wlan_b tp_data user-config nvcfg lte-config database'
# musl regex: no \b; word matches use grep -w separately.
MARKERS='HW_WLAN[0-9]?_[A-Z0-9_]+|HW_NIC[0-9]?_ADDR|pwrlevel[A-Za-z0-9_]+|pwrdiff[A-Za-z0-9_]+|ER701CAL|[Ww][Ll][Aa][Nn][0-9]?_?[Mm][Aa][Cc]'
strs() { tr -cs '\040-\176' '\n' < "$1" 2>/dev/null; }   # printable runs, streamed (no temp copy)

row() { printf '%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$4" "$5" >> "$SUM"; }
printf 'kind\tname\tbytes\tsha256\tnote\n' > "$SUM"
row meta tool 0 - "read-factory-records.sh v1"
row meta kernel 0 - "$(uname -r)"
row meta time 0 - "$(date -u +%Y-%m-%dT%H:%M:%SZ)"

# Resolve partition labels to devices (mmcblk numbering varies per boot).
for d in /sys/class/block/*; do
	n=$(grep -s '^PARTNAME=' "$d/uevent" | cut -d= -f2)
	[ -n "$n" ] && printf '%s %s %s\n' "$n" "${d##*/}" "$(cat "$d/size" 2>/dev/null)"
done > "$PRIV/labels.txt"

for label in $CAND; do
	set -- $(grep "^$label " "$PRIV/labels.txt")
	[ $# -eq 3 ] || { row part "$label" 0 - "not present"; continue; }
	dev=/dev/$2 bytes=$(( $3 * 512 ))
	[ -r "$dev" ] || { row part "$label" "$bytes" - "unreadable"; continue; }
	h=$(sha256sum < "$dev" | cut -d' ' -f1)
	nonblank=$(tr -d '\000\377' < "$dev" | wc -c | tr -d ' ')
	row part "$label" "$bytes" "$h" "non-00/FF-bytes=$nonblank"
	[ "$nonblank" -eq 0 ] && continue
	# Marker names and shapes only (never values). Each pass streams the device again.
	strs "$dev" | grep -oE "$MARKERS" | sort | uniq -c | while read -r c m; do
		row marker "$label" 0 - "$m x$c"
	done
	strs "$dev" | grep -owE 'ther|xcap' | sort | uniq -c | while read -r c m; do
		row marker "$label" 0 - "$m x$c"
	done
	hex28=$(strs "$dev" | grep -cE '^[0-9a-fA-F]{28}$')
	macs=$(strs "$dev" | grep -oE '([0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}' | wc -l | tr -d ' ')
	row shape "$label" 0 - "hex28-lines=$hex28 colon-mac-like=$macs"
done

# Heritage filesystem files carrying calibration markers (paths/hashes private; count shared).
find /etc /lib /usr /root /overlay /data -xdev -type f -size -1024k 2>/dev/null \
	| while read -r f; do grep -qE 'ER701CAL|pwrlevelCCK|TX_POWER_CCK|HW_WLAN0' "$f" 2>/dev/null && echo "$f"; done \
	| sort -u > "$PRIV/fs-matches.txt"
while read -r f; do
	printf '%s\t%s\t%s\n' "$(sha256sum "$f" | cut -d' ' -f1)" "$(wc -c < "$f" | tr -d ' ')" "$f" >> "$PRIV/fs-matches.tsv"
done < "$PRIV/fs-matches.txt"
row fs calibration-marker-files 0 - "count=$(wc -l < "$PRIV/fs-matches.txt" | tr -d ' ') (paths in private/fs-matches.tsv)"
sed 's#^/\([a-z]*\)/.*#\1#' "$PRIV/fs-matches.txt" | sort | uniq -c | while read -r c top; do row fs "/$top" 0 - "files=$c"; done

# Loaded Wi-Fi module parameters: names shared, values private (may include a MAC).
for p in /sys/module/8189es/parameters/*; do
	[ -r "$p" ] || continue
	printf '%s=%s\n' "${p##*/}" "$(cat "$p" 2>/dev/null)" >> "$PRIV/8189es-parameters.txt"
	row modparam "${p##*/}" 0 - "value private"
done

(cd "$PRIV" && find . -type f | sort | xargs sha256sum > ../private.SHA256SUMS) 2>/dev/null
row meta private-manifest 0 "$(sha256sum "$OUT/private.SHA256SUMS" | cut -d' ' -f1)" private.SHA256SUMS
echo "done: $OUT"
echo "review, then share: $SUM"
echo "keep private: $PRIV"
