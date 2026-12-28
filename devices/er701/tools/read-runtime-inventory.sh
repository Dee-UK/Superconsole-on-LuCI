#!/bin/sh
# ER701 read-only heritage runtime inventory (input 4 continuation, Codex issue #5 7416291717).
#
# Collects, without running any of it:
#   - the heritage er701-* scripts (boot-policy, boot-anchor, usb-recovery, modem, wifi,
#     rc.d copies, hotplug handlers) with hashes and the lines that touch slots, misc,
#     boot_para, partitions, reboot, sysfs writes or the modem;
#   - every ELF/shared object on the root that no installed package owns (the heritage
#     T830 runtime), with hashes, copied privately for offline dependency parsing;
#   - running service/process identities (procd service list, process owners);
#   - existing modem mode readback (CCCI boot state, ccmni link states) by reading files only.
#
# Never invokes the scripts or binaries, never talks to the modem (no AT/MIPC), never
# writes partitions/sysfs, never changes slots or reboots. Run over Ethernet, USB unplugged.
#
#   SUMMARY.tsv  MACs/credential lines redacted; review, then share
#   private/     script copies, ELF copies, full service/process lists: keep private
#
# Usage: sh read-runtime-inventory.sh [output-dir]
set -u
umask 077
OUT=${1:-/tmp/er701-runtime-$(date -u +%Y%m%dT%H%M%SZ)}
SUM="$OUT/SUMMARY.tsv"
PRIV="$OUT/private"
case "$OUT" in /tmp/*) ;; *) echo "refusing: output must be under /tmp" >&2; exit 2;; esac
[ -e "$OUT" ] && { echo "refusing: $OUT exists" >&2; exit 2; }
mkdir -p "$PRIV/scripts" "$PRIV/elf" || exit 2

red() {
	sed -E 's/([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}/[mac]/g; s/[0-9A-Fa-f]{12}([^0-9A-Fa-f]|$)/[hex12]\1/g; s/([0-9]{1,3}\.){3}[0-9]{1,3}/[ip]/g' |
	awk 'tolower($0) ~ /(passw|secret|token|psk|private.?key|imei|imsi|iccid|serial|apn)/ {print "[redacted line]"; next} {print}' |
	tr '\t\n' '  ' | cut -c1-240
}
row() { printf '%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$(printf '%s' "$4" | red)" >> "$SUM"; }
hsh() { sha256sum "$1" 2>/dev/null | cut -d' ' -f1; }
# BusyBox od formatting differs between builds; compare bytes 2-4 ("ELF") directly.
is_elf() { [ "$(head -c 4 "$1" 2>/dev/null | tail -c 3)" = ELF ]; }

printf 'kind\tname\tsha256\tnote\n' > "$SUM"
row meta tool - "read-runtime-inventory.sh v2"
row meta kernel - "$(uname -r)"
row meta time - "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
row meta slot - "$(tr ' ' '\n' < /proc/cmdline | grep -E '^bootslot=' | head -1)"

# ---- 1. Heritage scripts: copy and read, never execute ----------------------------
KEY='dd |mmcblk|PARTNAME|by-partlabel|/misc|boot_para|bootslot|slot|reboot|poweroff|sysupgrade|mtd |> */sys/|>/sys/|/proc/sys|insmod|modprobe|rmmod|ccci|ccmni|mipc|md1|modem|/dev/ttyC|/dev/ccci|AT\+|watchdog|fw_|flock|sleep|logger|start_service|procd_'
for f in /etc/init.d/er701-* /usr/libexec/er701-* /usr/sbin/er701* /usr/bin/er701* /sbin/er701* \
	/lib/er701*/* /usr/lib/er701*/* /usr/share/er701*/* /etc/rc.d/S*er701* /etc/rc.d/K*er701* \
	/etc/hotplug.d/*/*er701* /etc/hotplug.d/*/*ccmni* /etc/uci-defaults/*er701* /etc/rc.local \
	/etc/er701-normal-operation/* /etc/er701-boot-control/* /etc/er701-tune.sh /etc/er701-*-id \
	/lib/firmware/er701/*.sha256 /usr/libexec/er701-trial-reboot; do
	[ -f "$f" ] || continue
	[ -L "$f" ] && continue
	if is_elf "$f"; then row script-elf "$f" "$(hsh "$f")" "ELF, listed under section 2"; continue; fi
	n=$(echo "$f" | tr '/' '_')
	cp -p "$f" "$PRIV/scripts/$n" 2>/dev/null
	row script "$f" "$(hsh "$f")" "$(wc -c < "$f" | tr -d ' ') bytes; $(head -1 "$f" | cut -c1-40)"
	grep -nE "$KEY" "$f" 2>/dev/null | head -60 | while IFS= read -r line; do row script-line "$f" - "$line"; done
done
# rc.d entries that are not symlinks (seen in the startup inventory)
for l in /etc/rc.d/*; do
	[ -e "$l" ] || [ -L "$l" ] || continue
	if [ -L "$l" ]; then [ -e "$l" ] || row rc.d-dangling "${l##*/}" - "-> $(readlink "$l")"
	else row rc.d-regular "${l##*/}" "$(hsh "$l")" "regular file, $(wc -c < "$l" | tr -d ' ') bytes"; fi
done

# ---- 2. Unpackaged ELF runtime ----------------------------------------------------------
OWN="$OUT/owned.txt"
if [ -r /lib/apk/db/installed ]; then
	awk '/^F:/{d=substr($0,3)} /^R:/{print "/" d "/" substr($0,3)}' /lib/apk/db/installed | sort -u > "$OWN"
	row meta package-db - "apk installed db, $(wc -l < "$OWN" | tr -d ' ') owned paths"
elif [ -d /usr/lib/opkg/info ]; then
	cat /usr/lib/opkg/info/*.list 2>/dev/null | sort -u > "$OWN"
	row meta package-db - "opkg lists, $(wc -l < "$OWN" | tr -d ' ') owned paths"
else
	: > "$OWN"; row meta package-db - "no package database found; every ELF is listed"
fi
find /opt /usr /lib /sbin /bin /etc -xdev -type f 2>/dev/null | sort | while IFS= read -r f; do
	is_elf "$f" || continue
	grep -qxF "$f" "$OWN" && continue
	n=$(echo "$f" | tr '/' '_')
	cp -p "$f" "$PRIV/elf/$n" 2>/dev/null
	row elf-unowned "$f" "$(hsh "$f")" "$(wc -c < "$f" | tr -d ' ') bytes"
done
# Non-ELF modem runtime data under /opt (names, sizes, hashes only; contents stay put)
find /opt -xdev -type f 2>/dev/null | sort | while IFS= read -r f; do
	is_elf "$f" && continue
	row opt-file "$f" "$(hsh "$f")" "$(wc -c < "$f" | tr -d ' ') bytes"
done

# ---- 3. Startup identities -----------------------------------------------------------------
ubus call service list > "$PRIV/service-list.json" 2>/dev/null
if [ -s "$PRIV/service-list.json" ]; then
	# One row per service instance: name, then its command (argv), redacted.
	awk '
	/^\t"[^"]+": \{$/ && depth==1 {svc=$1; gsub(/[":{\t ]/,"",svc)}
	/"command": \[/ {cmd=""; incmd=1; next}
	incmd && /\]/ {incmd=0; print svc "\t" cmd; next}
	incmd {line=$0; gsub(/^[\t ]+|,$|"/,"",line); cmd=cmd " " line}
	{n=gsub(/\{/,"{"); m=gsub(/\}/,"}"); depth+=n-m}
	' "$PRIV/service-list.json" | while IFS="$(printf '\t')" read -r svc cmd; do row service "$svc" - "$cmd"; done
fi
ps w > "$PRIV/ps.txt" 2>/dev/null
grep -iE 'er701|modem|ccci|mipc|md_|mdlog|radiod|netagent|mtk|t830|gsm|atci|tele' "$PRIV/ps.txt" | grep -v grep | head -40 |
	while IFS= read -r line; do row process - - "$line"; done

# ---- 4. Modem mode readback (files only) -----------------------------------------------------
[ -d /sys/kernel/ccci ] && row ccci-sysfs - - "$(ls /sys/kernel/ccci | tr '\n' ' ')"
[ -r /sys/kernel/ccci/boot ] && row ccci-boot - - "$(head -c 200 /sys/kernel/ccci/boot)"
row ccci-devices - - "$(ls /dev 2>/dev/null | grep -E '^(ccci|ttyC|ccmni)' | tr '\n' ' ')"
ip -o link 2>/dev/null | awk -F': ' '$2 ~ /^ccmni/ {split($3,a," "); print $2, a[1]}' | while IFS= read -r line; do row ccmni - - "$line"; done
for f in /var/run/er701* /tmp/er701* /var/state/er701* /tmp/run/er701*; do
	[ -e "$f" ] || continue
	case "$f" in "$OUT"*) continue;; esac
	if [ -f "$f" ]; then row state "$f" "$(hsh "$f")" "$(wc -c < "$f" | tr -d ' ') bytes"; else row state "$f" - "$( [ -d "$f" ] && echo dir || echo other)"; fi
done
rm -f "$OWN"
echo "done: $OUT"
echo "review, then share: $SUM"
echo "keep private: $PRIV"
