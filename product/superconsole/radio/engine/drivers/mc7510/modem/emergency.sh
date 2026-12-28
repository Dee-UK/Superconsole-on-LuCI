#!/bin/sh
set -u
D=/tmp/mc7510-cellscan-controlled
window=$(cat "$D/window")
case "$window" in ''|*[!0-9]*) echo invalid_window; exit 2;; esac
test "$window" -ge 1 && test "$window" -le 600 || exit 2
boot=$(cat /proc/sys/kernel/random/boot_id)
i=0
while test ! -e "$D/scan-started"; do sleep 1; i=$((i+1)); test "$i" -lt 60 || exit; done
sleep "$((window+110))"
test "$boot" = "$(cat /proc/sys/kernel/random/boot_id)" || exit
test "$(cat "$D/recovery" 2>/dev/null)" != recovered || exit
# Independent of a blocked guardian or ubus request; one reboot maximum.
mkdir "$D/reboot-lock" 2>/dev/null || exit
echo hard_deadline_reboot > "$D/recovery"
dest="/root/cellscan-controlled-emergency-$(date -u +%Y%m%dT%H%M%S).tgz"
if tar -czf "$dest" -X "$D/exclude" -C /tmp mc7510-cellscan-controlled; then sync; /sbin/reboot; fi
