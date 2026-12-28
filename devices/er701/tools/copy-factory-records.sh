#!/bin/sh
# ER701 read-only private copy of the Wi-Fi factory records (ER701-FACTORY-RECORDS.md step 2).
#
# Copies, read-only, the partitions that step 1 identified (wlan_a, wlan_b, tp_data,
# user-config), the heritage files carrying calibration markers, and the 8189es module
# parameters into one private directory in /tmp, for transfer to the workstation with scp.
# Never writes a partition, loads modules, touches the radio or reboots.
#
# EVERYTHING this writes is private unit data (calibration, MAC addresses, configuration).
# Keep it off GitHub, issues and chat; return it only encrypted via
# er701-private-evidence-exchange-v1.
#
# Usage: sh copy-factory-records.sh [output-dir]
set -u
umask 077
OUT=${1:-/tmp/er701-factory-copy-$(date -u +%Y%m%dT%H%M%SZ)}
case "$OUT" in /tmp/*) ;; *) echo "refusing: output must be under /tmp" >&2; exit 2;; esac
[ -e "$OUT" ] && { echo "refusing: $OUT exists" >&2; exit 2; }
mkdir -p "$OUT/fs" || exit 2

dev_of() { for d in /sys/class/block/*; do grep -qx "PARTNAME=$1" "$d/uevent" 2>/dev/null && { echo "/dev/${d##*/}"; return; }; done; }
need=0
for l in wlan_a wlan_b tp_data user-config; do
	d=$(dev_of "$l"); [ -n "$d" ] || { echo "missing partition $l" >&2; exit 2; }
	need=$((need + $(cat "/sys/class/block/${d#/dev/}/size") / 2))
done
free=$(df -k /tmp | awk 'NR==2 {print $4}')
[ "$free" -gt $((need + 8192)) ] || { echo "refusing: /tmp has ${free} KiB, need ~$((need + 8192))" >&2; exit 2; }

for l in wlan_a wlan_b tp_data user-config; do
	dd if="$(dev_of "$l")" of="$OUT/$l.img" bs=65536 2>/dev/null || echo "read error on $l" >&2
done
find /etc /lib /usr /root /overlay /data -xdev -type f -size -1024k 2>/dev/null \
	| while read -r f; do grep -qE 'ER701CAL|pwrlevelCCK|TX_POWER_CCK|HW_WLAN0' "$f" 2>/dev/null && echo "$f"; done \
	| sort -u | while read -r f; do
		cp "$f" "$OUT/fs/$(echo "${f#/}" | tr '/' '_')"
		echo "$f" >> "$OUT/fs/PATHS.txt"
	done
for p in /sys/module/8189es/parameters/*; do
	[ -r "$p" ] && printf '%s=%s\n' "${p##*/}" "$(cat "$p" 2>/dev/null)" >> "$OUT/8189es-parameters.txt"
done
(cd "$OUT" && find . -type f ! -name SHA256SUMS | sort | xargs sha256sum > SHA256SUMS)
echo "done: $OUT (private; copy with scp, then delete from the unit)"
