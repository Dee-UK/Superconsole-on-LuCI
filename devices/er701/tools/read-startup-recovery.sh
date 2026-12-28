#!/bin/sh
# ER701 read-only startup and recovery inventory (input 4 of ER701-ENGINEERING-START.md).
#
# Answers, from the running unit without changing it:
#   - what starts the board on the heritage firmware: inittab, preinit, rc.d order,
#     module autoload lists, hotplug handlers, and which scripts touch GPIO153, SDIO,
#     the RTL8189ES module, the calibration file, slots, misc or the watchdog;
#   - who owns GPIO153 now (gpiolib/pinmux views, if debugfs is already mounted);
#   - the A/B recovery state: misc and boot_para contents, the eMMC boot areas that hold
#     the preloader, watchdog configuration, panic policy and pstore records.
#
# Reads files, sysfs and block devices only. Never writes a partition or sysfs file,
# never opens /dev/watchdog (opening it can arm it), never mounts debugfs, never loads
# modules, talks to the modem, changes slots or reboots. Run over the Ethernet
# management link with the USB cable unplugged.
#
#   SUMMARY.tsv  MACs redacted; review, then share (it becomes the evidence JSON)
#   private/     script copies, misc/boot_para copies, full gpio/dmesg views: keep private
#
# Usage: sh read-startup-recovery.sh [output-dir]
set -u
umask 077
OUT=${1:-/tmp/er701-startup-$(date -u +%Y%m%dT%H%M%SZ)}
SUM="$OUT/SUMMARY.tsv"
PRIV="$OUT/private"
case "$OUT" in /tmp/*) ;; *) echo "refusing: output must be under /tmp" >&2; exit 2;; esac
[ -e "$OUT" ] && { echo "refusing: $OUT exists" >&2; exit 2; }
mkdir -p "$PRIV" || exit 2

# Every value written to the summary passes through red(): MAC-shaped strings and lines
# that look like credentials are removed.
red() {
	sed -E 's/([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}/[mac]/g; s/[0-9A-Fa-f]{12}([^0-9A-Fa-f]|$)/[hex12]\1/g' |
	awk 'tolower($0) ~ /(passw|secret|token|psk|private.?key|imei|imsi|iccid|serial)/ {print "[redacted line]"; next} {print}' |
	tr '\t\n' '  ' | cut -c1-240
}
row() { printf '%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$(printf '%s' "$4" | red)" >> "$SUM"; }
dev_of() { for d in /sys/class/block/*; do grep -qx "PARTNAME=$1" "$d/uevent" 2>/dev/null && { echo "/dev/${d##*/}"; return; }; done; }
hsh() { sha256sum "$1" 2>/dev/null | cut -d' ' -f1; }
rd() { [ -r "$1" ] && head -c 200 "$1" 2>/dev/null | tr '\n' ' '; }

printf 'kind\tname\tsha256\tnote\n' > "$SUM"
row meta tool - "read-startup-recovery.sh v1"
row meta kernel - "$(uname -r)"
row meta time - "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
row meta uptime - "$(cut -d' ' -f1 /proc/uptime)s"
row meta cmdline-keys - "$(tr ' ' '\n' < /proc/cmdline | grep -E '^(bootslot|er701\.|androidboot\.|panic|rdinit|init|root|fstools)' | tr '\n' ' ')"
[ -r /etc/openwrt_release ] && row meta release - "$(grep -E 'DISTRIB_(RELEASE|REVISION|TARGET)' /etc/openwrt_release | tr '\n' ' ')"

# ---- 1. Startup chain ------------------------------------------------------------
[ -r /etc/inittab ] && row inittab /etc/inittab "$(hsh /etc/inittab)" "$(grep -v '^#' /etc/inittab | grep . | tr '\n' ';')"
for f in /etc/preinit /lib/preinit/*; do
	[ -f "$f" ] && row preinit "$f" "$(hsh "$f")" "$(wc -c < "$f" | tr -d ' ') bytes"
done
for l in /etc/rc.d/S* /etc/rc.d/K*; do
	[ -e "$l" ] || continue
	t=$(readlink "$l"); s=/etc/init.d/${t##*/}
	row rc.d "${l##*/}" "$(hsh "$s")" "-> ${t##*/}"
done
for s in /etc/init.d/*; do
	[ -f "$s" ] || continue
	ls /etc/rc.d/S*"${s##*/}" >/dev/null 2>&1 && en=enabled || en=disabled
	row init.d "${s##*/}" "$(hsh "$s")" "$en; $(grep -E '^(START|STOP|USE_PROCD)=' "$s" | tr '\n' ' ')"
done
for f in /etc/modules-boot.d/* /etc/modules.d/*; do
	[ -f "$f" ] && row modules "$f" "$(hsh "$f")" "$(grep -v '^#' "$f" | tr '\n' ' ')"
done
for f in /etc/hotplug.d/*/*; do
	[ -f "$f" ] && row hotplug "$f" "$(hsh "$f")" "$(wc -c < "$f" | tr -d ' ') bytes"
done
for f in /etc/rc.local /etc/uci-defaults/*; do
	[ -f "$f" ] && row local "$f" "$(hsh "$f")" "$(grep -cvE '^[[:space:]]*(#|$)' "$f") active lines"
done
[ -r /proc/modules ] && row lsmod - - "$(cut -d' ' -f1 /proc/modules | tr '\n' ' ')"

# Keyword hits in startup scripts and small heritage tools (text files under 256 KiB).
KEY='gpio ?153|gpio-153|gpio153|/gpio/export|8189|rtl81|sdio|mmc1|mmcblk|wifi-calibration|ER701CAL|bootslot|boot_para|/misc|PARTNAME|er701\.(recovery|mmc|diag_usb|openwrt)|watchdog|wdt|reboot|sysupgrade|bootctrl|slot_suffix|boot_[ab]|rootfs_[ab]|md1img|ccci|ccmni'
for f in /etc/inittab /etc/preinit /lib/preinit/* /etc/init.d/* /etc/hotplug.d/*/* /etc/rc.local \
	/etc/uci-defaults/* /lib/functions/*.sh /lib/upgrade/*.sh /sbin/* /usr/sbin/* /usr/bin/* \
	/usr/libexec/* /usr/share/er701*/* /opt/*/*; do
	[ -f "$f" ] || continue
	[ -L "$f" ] && continue
	[ "$(wc -c < "$f")" -lt 262144 ] || continue
	# Text only: skip files with a NUL byte in the first 512 bytes.
	[ "$(head -c 512 "$f" | tr -d '\000' | wc -c)" -eq "$(head -c 512 "$f" | wc -c)" ] || continue
	grep -nE "$KEY" "$f" 2>/dev/null | head -40 | while IFS= read -r line; do
		row hit "$f" - "$line"
	done
done
tar -cf "$PRIV/startup-files.tar" /etc/inittab /etc/preinit /lib/preinit /etc/init.d /etc/rc.d \
	/etc/hotplug.d /etc/modules.d /etc/modules-boot.d /etc/rc.local /etc/uci-defaults 2>/dev/null

# ---- 2. GPIO153 ownership ----------------------------------------------------------
for c in /sys/class/gpio/gpiochip*; do
	[ -d "$c" ] && row gpiochip "${c##*/}" - "label=$(rd "$c/label") base=$(rd "$c/base") ngpio=$(rd "$c/ngpio")"
done
for g in /sys/class/gpio/gpio[0-9]*; do
	[ -d "$g" ] && row gpio-exported "${g##*/}" - "direction=$(rd "$g/direction") value=$(rd "$g/value") active_low=$(rd "$g/active_low")"
done
DBG=$(awk '$3=="debugfs"{print $2; exit}' /proc/mounts)
if [ -n "$DBG" ]; then
	if [ -r "$DBG/gpio" ]; then
		cat "$DBG/gpio" > "$PRIV/debugfs-gpio.txt" 2>/dev/null
		grep -E 'gpiochip|gpio-15[0-9] |gpio-10[0-9] |GPIO15[0-9]|GPIO10[0-9]' "$PRIV/debugfs-gpio.txt" | head -20 |
			while IFS= read -r line; do row gpio-debugfs - - "$line"; done
	fi
	for p in "$DBG"/pinctrl/*/pinmux-pins; do
		[ -r "$p" ] || continue
		grep -E '^pin (102|153) ' "$p" | while IFS= read -r line; do row pinmux "${p%/pinmux-pins}" - "$line"; done
	done
else
	row gpio-debugfs - - "debugfs not mounted; not mounted by this tool"
fi

# Kernel log timing for the SDIO/Wi-Fi/startup path (full excerpt private).
dmesg 2>/dev/null | grep -iE 'mmc1|sdio|8189|rtw|rtl|msdc|gpio|regulator|vmc|watchdog|wdt|reboot|bootslot|procd|init:|preinit|ccci|ccmni|pstore|ramoops' > "$PRIV/dmesg-startup.txt"
grep -iE 'mmc1|sdio|8189|msdc1|procd: - |preinit|watchdog|wdt|pstore|ramoops' "$PRIV/dmesg-startup.txt" | head -50 |
	while IFS= read -r line; do row dmesg - - "$line"; done

# ---- 3. Recovery state ---------------------------------------------------------------
for p in misc boot_para; do
	d=$(dev_of "$p"); [ -n "$d" ] || { row recovery "$p" - "not present"; continue; }
	dd if="$d" of="$PRIV/$p.bin" bs=4096 2>/dev/null
	row recovery "$p" "$(hsh "$PRIV/$p.bin")" "$(wc -c < "$PRIV/$p.bin" | tr -d ' ') bytes; strings: $(head -c 65536 "$PRIV/$p.bin" | tr -cs '\040-\176' '\n' | grep -E '.{4,}' | head -8 | tr '\n' '|')"
done
# AOSP bootloader_control lives at misc offset 2048 (slot suffix, magic "BCAB", version,
# slot count/recovery tries, then 2 bytes per slot). Raw 32 bytes for decoding; no identity.
if [ -f "$PRIV/misc.bin" ]; then
	row misc-0x800 - - "$(dd if="$PRIV/misc.bin" bs=1 skip=2048 count=32 2>/dev/null | hexdump -v -e '32/1 "%02x " "\n"')"
	row misc-0x0 - - "$(dd if="$PRIV/misc.bin" bs=1 count=64 2>/dev/null | hexdump -v -e '64/1 "%02x " "\n"')"
	hexdump -C "$PRIV/misc.bin" 2>/dev/null | grep -v '^\*' | grep -v ' 00 00 00 00 00 00 00 00  00 00 00 00 00 00 00 00 ' | head -24 |
		while IFS= read -r line; do row misc-nonzero - - "$line"; done
fi
# eMMC hardware boot areas (preloader). Read-only flags and hashes; never toggled.
for b in /sys/class/block/mmcblk*boot[01]; do
	[ -d "$b" ] || continue
	n=${b##*/}
	row emmc-boot "$n" "$(sha256sum < "/dev/$n" 2>/dev/null | cut -d' ' -f1)" "bytes=$(( $(cat "$b/size") * 512 )) force_ro=$(rd "$b/force_ro") ro_lock=$(rd "$b/ro_lock_until_next_power_on")"
done
for c in /sys/bus/mmc/devices/*; do
	[ -d "$c" ] && row mmc-card "${c##*/}" - "type=$(rd "$c/type") name=$(rd "$c/name") manfid=$(rd "$c/manfid") rev=$(rd "$c/rev") vendor=$(rd "$c/vendor") device=$(rd "$c/device")"
done
for w in /sys/class/watchdog/watchdog*; do
	[ -d "$w" ] && row watchdog "${w##*/}" - "identity=$(rd "$w/identity") state=$(rd "$w/state") timeout=$(rd "$w/timeout") pretimeout=$(rd "$w/pretimeout") nowayout=$(rd "$w/nowayout") bootstatus=$(rd "$w/bootstatus") status=$(rd "$w/status")"
done
row panic - - "panic=$(rd /proc/sys/kernel/panic) panic_on_oops=$(rd /proc/sys/kernel/panic_on_oops) hung_task_panic=$(rd /proc/sys/kernel/hung_task_panic 2>/dev/null)"
for f in /sys/fs/pstore/*; do
	[ -f "$f" ] && row pstore "${f##*/}" - "$(wc -c < "$f" | tr -d ' ') bytes"
done
for t in fw_printenv fw_setenv bootctrl mtk_bootctrl er701-bootctl er701-recovery sysupgrade; do
	p=$(command -v "$t" 2>/dev/null) && row tool "$t" "$(hsh "$p")" "$p"
done

echo "done: $OUT"
echo "review, then share: $SUM"
echo "keep private: $PRIV"
