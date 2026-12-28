#!/bin/sh
# ER701 read-only SDIO/RTL8189ES readback (ER701-BOARD-GRAPH.md, input 2 follow-up).
#
# Records how the Wi-Fi SDIO function is enumerated and powered on the running unit:
# SDIO function IDs/index and driver binding, MMC host mapping, the VMC/VUSB regulator
# state, the Wi-Fi netdev/phy binding, MSDC interrupt counts, loaded Wi-Fi module and
# firmware file hashes, and the kernel's SDIO/Wi-Fi probe log.
#
# Reads sysfs/procfs only. No debugfs, no writes, no GPIO export, no module load or
# unload, no interface up/down, no scan, no reboot. Run over the Ethernet management link.
#
#   private/        unredacted copies (may contain MAC addresses or eMMC CID): keep private
#   SUMMARY.tsv     IDs, names, states and hashes only: review, then it may be shared
#   DMESG-REDACTED.txt  SDIO/Wi-Fi probe lines with MAC-like values masked: review before sharing
#
# Usage: sh read-sdio-wifi.sh [output-dir]
set -u
umask 077
OUT=${1:-/tmp/er701-sdio-wifi-$(date -u +%Y%m%dT%H%M%SZ)}
PRIV="$OUT/private"; SUM="$OUT/SUMMARY.tsv"
case "$OUT" in /tmp/*) ;; *) echo "refusing: output must be under /tmp" >&2; exit 2;; esac
[ -e "$OUT" ] && { echo "refusing: $OUT exists" >&2; exit 2; }
mkdir -p "$PRIV" || exit 2
row() { printf '%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$4" >> "$SUM"; }
rd() { [ -r "$1" ] && tr -d '\n' < "$1" 2>/dev/null; }
lnk() { [ -e "$1" ] && readlink "$1" | sed 's#.*/##'; }
MASK='s/([0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}/xx:xx:xx:xx:xx:xx/g'

printf 'kind\tname\tfield\tvalue\n' > "$SUM"
row meta tool version "read-sdio-wifi.sh v1"
row meta kernel release "$(uname -r)"
row meta time utc "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
row meta uptime seconds "$(cut -d' ' -f1 /proc/uptime)"

# MMC hosts and the device behind each (the host->controller mapping varies per boot).
for h in /sys/class/mmc_host/*; do
	[ -e "$h" ] || continue
	row mmc_host "${h##*/}" controller "$(readlink -f "$h/device" | sed 's#.*/##')"
done

# Cards on each host. eMMC cid/serial are per-unit identity: private only.
for c in /sys/bus/mmc/devices/*; do
	[ -e "$c" ] || continue
	n=${c##*/}
	row mmc_card "$n" type "$(rd "$c/type")"
	row mmc_card "$n" driver "$(lnk "$c/driver")"
	for f in cid csd serial name manfid oemid date fwrev hwrev ocr rca; do
		[ -r "$c/$f" ] && printf '%s\t%s\n' "$f" "$(rd "$c/$f")" >> "$PRIV/mmc-$n.txt"
	done
done

# SDIO functions: vendor/device/class identify the chip; the name gives host:rca:function.
for f in /sys/bus/sdio/devices/*; do
	[ -e "$f" ] || continue
	n=${f##*/}
	row sdio_func "$n" function-index "${n##*:}"
	for a in vendor device class revision; do
		[ -r "$f/$a" ] && row sdio_func "$n" "$a" "$(rd "$f/$a")"
	done
	row sdio_func "$n" driver "$(lnk "$f/driver")"
	row sdio_func "$n" modalias "$(rd "$f/modalias")"
	row sdio_func "$n" host-controller "$(readlink -f "$f" | grep -o '[0-9a-f]*\.mmc' | head -1)"
	row sdio_func "$n" runtime-pm "$(rd "$f/power/runtime_status")"
	cat "$f/uevent" > "$PRIV/sdio-$n.uevent" 2>/dev/null
done

# Regulators by name. Values come from the regulator framework (sysfs), not debugfs.
for r in /sys/class/regulator/*; do
	nm=$(rd "$r/name")
	case "$nm" in vmc|vusb|vio18|vaux18|vcn15|vcn18*|vcn33*|vwifi*|wlan*|falcon*)
		row regulator "$nm" state "$(rd "$r/state")"
		row regulator "$nm" microvolts "$(rd "$r/microvolts")"
		row regulator "$nm" num_users "$(rd "$r/num_users")"
		row regulator "$nm" consumers "$(ls "$r" 2>/dev/null | grep -v -E '^(device|power|subsystem|uevent|name|type|state|microvolts|microamps|num_users|min_microvolts|max_microvolts|suspend_.*|status|bypass|opmode|requested_microamps|min_microamps|max_microamps)$' | tr '\n' ' ')"
		;;
	esac
done

# Network interfaces on SDIO (Wi-Fi). MAC address private only.
for i in /sys/class/net/*; do
	d=$(readlink -f "$i/device" 2>/dev/null) || continue
	case "$d" in *mmc*|*sdio*) ;; *) continue;; esac
	n=${i##*/}
	row wifi_netdev "$n" sdio-function "${d##*/}"
	row wifi_netdev "$n" driver "$(lnk "$i/device/driver")"
	row wifi_netdev "$n" operstate "$(rd "$i/operstate")"
	row wifi_netdev "$n" phy "$(ls "$i/phy80211" 2>/dev/null >/dev/null && lnk "$i/phy80211")"
	rd "$i/address" > "$PRIV/netdev-$n.address"
done
command -v iw >/dev/null && iw dev > "$PRIV/iw-dev.txt" 2>&1 && iw list > "$PRIV/iw-list.txt" 2>&1

# Interrupts for the MSDC/MMC hosts.
grep -iE 'mmc|msdc|sdio' /proc/interrupts | while read -r line; do
	irq=$(echo "$line" | cut -d: -f1 | tr -d ' ')
	row interrupt "$irq" line "$(echo "$line" | tr -s ' ')"
done

# Wi-Fi modules and firmware files (names and hashes; contents stay on the unit).
lsmod 2>/dev/null | grep -iE 'rtl|8189|rtw|cfg80211|mac80211' | while read -r m s u rest; do
	row module "$m" size "$s"
done
for fw in /lib/firmware/rtl* /lib/firmware/rtlwifi/* /lib/firmware/rtw* /lib/firmware/*8189* /lib/firmware/*calib*; do
	[ -f "$fw" ] && row firmware "${fw#/lib/firmware/}" sha256 "$(sha256sum "$fw" | cut -d' ' -f1) bytes=$(wc -c < "$fw" | tr -d ' ')"
done

# Probe log: full copy private, filtered and MAC-masked copy for review.
dmesg > "$PRIV/dmesg.txt" 2>/dev/null
grep -iE 'mmc[0-9]|msdc|sdio|rtl|8189|rtw|wlan|cfg80211|regulator.*vmc|gpio.*153' "$PRIV/dmesg.txt" \
	| sed -E "$MASK" > "$OUT/DMESG-REDACTED.txt"
row meta dmesg-filtered lines "$(wc -l < "$OUT/DMESG-REDACTED.txt" | tr -d ' ')"

(cd "$PRIV" && find . -type f | sort | xargs sha256sum > ../private.SHA256SUMS) 2>/dev/null
row meta private-manifest sha256 "$(sha256sum "$OUT/private.SHA256SUMS" | cut -d' ' -f1)"
echo "done: $OUT"
echo "review, then share: $SUM and $OUT/DMESG-REDACTED.txt"
echo "keep private: $PRIV"
