#!/bin/sh
# ER701 read-only base/modem firmware fingerprint (input 4 of ER701-ENGINEERING-START.md).
#
# Hashes every A/B firmware partition pair (bootloader, TEE, power/security
# co-processors, MED MCU, modem image/DSP, GNSS, modem config), reads the printable
# header strings of each image (image name/version), compares slot A with slot B, and
# compares the heritage overlay's modem image file and /lib/firmware blobs with the
# partitions. Answers: does the running slot B use TP-Link's stock base/modem firmware?
#
# Reads block devices and files only: never writes a partition, loads modules, talks to
# the modem, changes slots or reboots. Run over the Ethernet management link.
#
#   SUMMARY.tsv  sizes, hashes, A/B equality, header and version/build strings: review, then share
#
# Usage: sh read-firmware-slots.sh [output-dir]
set -u
umask 077
OUT=${1:-/tmp/er701-firmware-slots-$(date -u +%Y%m%dT%H%M%SZ)}
SUM="$OUT/SUMMARY.tsv"
case "$OUT" in /tmp/*) ;; *) echo "refusing: output must be under /tmp" >&2; exit 2;; esac
[ -e "$OUT" ] && { echo "refusing: $OUT exists" >&2; exit 2; }
mkdir -p "$OUT" || exit 2
PAIRS='lk tee spmfw sspm mcupm dpm pi_img medmcu md1img md1dsp connsys_gnss mcf1 mcf2'
SINGLE='boot_para misc seccfg'

row() { printf '%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$4" "$5" >> "$SUM"; }
dev_of() { for d in /sys/class/block/*; do grep -qx "PARTNAME=$1" "$d/uevent" 2>/dev/null && { echo "/dev/${d##*/}"; return; }; done; }
size_of() { echo $(( $(cat "/sys/class/block/${1#/dev/}/size") * 512 )); }
# Printable header strings (image name/version) from the first 1 KiB, deduplicated.
hdr() { head -c 1024 "$1" 2>/dev/null | tr -cs '\040-\176' '\n' | grep -E '.{4,}' | head -6 | tr '\n' '|' | cut -c1-200; }
# Count of bytes that are neither 0x00 nor 0xFF: a rough measure of how much of the
# partition holds an image.
used() { tr -d '\000\377' < "$1" | wc -c | tr -d ' '; }
# Version/build strings anywhere in the image (v2): unique, first 10, for A/B comparison.
VER='MOLY\.[A-Za-z0-9._]+|[Vv]ersion[ :=]+[A-Za-z0-9._-]{3,}|[Vv][0-9]+\.[0-9]+(\.[0-9]+)+[A-Za-z0-9._-]*|20[0-9][0-9][/-][01][0-9][/-][0-3][0-9]|(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) +[0-9]{1,2} +20[0-9][0-9]|[Bb]uild[ :=_-]+[A-Za-z0-9._:-]{3,}|TP-?LINK[A-Za-z0-9 ._-]*|ER701[A-Za-z0-9._-]*|lk[-_ ][Vv]?[0-9][A-Za-z0-9._-]*'
vers() { tr -cs '\040-\176' '\n' < "$1" 2>/dev/null | grep -oE "$VER" | awk '!seen[$0]++' | head -10 | tr '\n' '|' | cut -c1-400; }

printf 'kind\tname\tbytes\tsha256\tnote\n' > "$SUM"
row meta tool 0 - "read-firmware-slots.sh v2"
row meta kernel 0 - "$(uname -r)"
row meta slot 0 - "$(tr ' ' '\n' < /proc/cmdline | grep -E '^bootslot=' | head -1)"
row meta time 0 - "$(date -u +%Y-%m-%dT%H:%M:%SZ)"

for p in $PAIRS; do
	ha=- hb=-
	for s in a b; do
		d=$(dev_of "${p}_$s")
		if [ -z "$d" ]; then row part "${p}_$s" 0 - "not present"; continue; fi
		h=$(sha256sum < "$d" | cut -d' ' -f1)
		row part "${p}_$s" "$(size_of "$d")" "$h" "non-00/FF=$(used "$d") hdr=$(hdr "$d")"
		row version "${p}_$s" 0 - "$(vers "$d")"
		[ "$s" = a ] && ha=$h || hb=$h
	done
	if [ "$ha" != - ] && [ "$hb" != - ]; then
		[ "$ha" = "$hb" ] && row pair "$p" 0 - "A == B" || row pair "$p" 0 - "A != B"
	fi
done
for p in $SINGLE; do
	d=$(dev_of "$p"); [ -n "$d" ] || continue
	row part "$p" "$(size_of "$d")" "$(sha256sum < "$d" | cut -d' ' -f1)" "non-00/FF=$(used "$d")"
done

# Heritage modem/firmware files and their relation to the partitions.
for f in /opt/er701-modem-private/firmware/* /lib/firmware/* /lib/firmware/*/*; do
	[ -f "$f" ] || continue
	n=$(wc -c < "$f" | tr -d ' ')
	h=$(sha256sum "$f" | cut -d' ' -f1)
	match=-
	for p in md1img md1dsp medmcu sspm mcupm spmfw dpm; do
		for s in a b; do
			d=$(dev_of "${p}_$s"); [ -n "$d" ] || continue
			[ "$n" -le "$(size_of "$d")" ] || continue
			[ "$(head -c "$n" "$d" | sha256sum | cut -d' ' -f1)" = "$h" ] && match="$match ${p}_$s"
		done
	done
	row file "$f" "$n" "$h" "equals-partition-prefix:${match#- }"
done
echo "done: $OUT"
echo "review, then share: $SUM"
