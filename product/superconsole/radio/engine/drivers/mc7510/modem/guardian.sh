#!/bin/sh
# Detached device-side recovery. No dependence on SSH, WAN or uloop progress.
set -u
D=/tmp/mc7510-cellscan-controlled
window=$(cat "$D/window")
case "$window" in ''|*[!0-9]*) echo invalid_window; exit 2;; esac
test "$window" -ge 1 && test "$window" -le 600 || exit 2
at() { "$D/bound" 12 ubus -t10 call zwrt_zte_mdm.api run_at_process "{\"cmd\":\"$1\"}"; }
healthy() {
    r=$(at 'AT+CEREG?') || return 1
    if ! echo "$r" | grep -Eq '\+CEREG: [0-9]+,[15]([^0-9]|$)'; then
        r=$(at 'AT+C5GREG?') || return 1
        echo "$r" | grep -Eq '\+C5GREG: [0-9]+,[15]([^0-9]|$)' || return 1
    fi
    at 'AT+CGATT?' | grep -q '+CGATT: 1' || return 1
    ping -c 1 -W 2 1.1.1.1 >/dev/null 2>&1
}
echo "guardian started $(date -u)"
boot=$(cat /proc/sys/kernel/random/boot_id)
i=0
while test ! -e "$D/scan-started"; do
    sleep 1; i=$((i+1))
    if test "$i" -ge 60; then "$D/restore.sh"; echo no_scan_restored > "$D/recovery"; exit; fi
done
# A successful terminal reply ends the measurement before its maximum window.
# Keep this decision in the independent guardian, not in the host connection.
i=0
while test "$i" -lt "$((window+2))"; do
    if grep -q '"cancel_seen":1,' "$D/status.json" 2>/dev/null; then break; fi
    if grep -q '"scan_seen":1,' "$D/status.json" 2>/dev/null; then
        echo terminal_success_before_deadline; break
    fi
    sleep 1; i=$((i+1))
done
test "$boot" = "$(cat /proc/sys/kernel/random/boot_id)" || exit
touch "$D/cancel"
sleep 3
if ! grep -q '"cancel_seen":1,"cancel_result":0' "$D/status.json" 2>/dev/null; then
    echo 'fallback AT cancel'; at 'AT+ECELLMEAS=0'
fi
if healthy; then echo recovered > "$D/recovery"; exit; fi
echo 'restore normal modem scan modes'
at 'AT+ECELLMEAS=0'
at 'AT+ECOPS=0'
at 'AT+EMSR=0,0'
i=0
while test "$i" -lt 3; do sleep 5; if healthy; then echo recovered > "$D/recovery"; exit; fi; i=$((i+1)); done
echo 'restore AP status/data managers'
"$D/restore.sh"
"$D/bound" 15 /etc/init.d/zte_topsw_data restart
i=0
while test "$i" -lt 3; do sleep 5; if healthy; then echo recovered > "$D/recovery"; exit; fi; i=$((i+1)); done
# Last resort, only for this marked, authorized test, once in this boot.
# Preserve the bounded evidence before /tmp is cleared.
echo reboot_required > "$D/recovery"
mkdir "$D/reboot-lock" 2>/dev/null || exit
dest="/root/cellscan-controlled-emergency-$(date -u +%Y%m%dT%H%M%S).tgz"
if tar -czf "$dest" -X "$D/exclude" -C /tmp mc7510-cellscan-controlled; then
    sync; echo "saved $dest; recovery failed, rebooting once"; /sbin/reboot
else
    echo evidence_save_failed_no_reboot > "$D/recovery"
fi
