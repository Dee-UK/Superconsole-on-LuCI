#!/bin/sh
# One long-lived management connection; recovery guardians survive its loss.
set -eu
D=/tmp/mc7510-cellscan-controlled
cleanup() {
    if test -n "${reader:-}" && test -r /proc/$reader/status && grep -Eq "^PPid:[[:space:]]*$$$" /proc/$reader/status; then kill "$reader" 2>/dev/null || true; fi
    if test -e "$D/scan-started"; then touch "$D/cancel"; else
        "$D/restore.sh" >/dev/null 2>&1 || true
        for task in guardian emergency; do
            p=$(cat "$D/$task.pid" 2>/dev/null || true)
            if test -n "$p" && test -r /proc/$p/cmdline && test "$(tr '\000' '\n' < /proc/$p/cmdline | sed -n '2p')" = "$D/$task.sh"; then kill "$p" 2>/dev/null || true; fi
        done
        rmdir /tmp/mc7510-cellscan-deploy.lock 2>/dev/null || true
    fi
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
nohup "$D/guardian.sh" > "$D/guardian.log" 2>&1 </dev/null & echo $! > "$D/guardian.pid"
nohup "$D/emergency.sh" > "$D/emergency.log" 2>&1 </dev/null & echo $! > "$D/emergency.pid"
nohup "$D/relaunch.sh" > "$D/daemon.log" 2>&1 </dev/null & echo $! > "$D/daemon.pid"
# EOF or Stop requests cancellation without depending on the UI polling loop.
exec 3<&0
( read -r command || true; touch "$D/user-stop" "$D/cancel" ) <&3 & reader=$!
exec 3<&-
i=0
while test ! -r "$D/status.json"; do sleep 1; i=$((i+1)); test "$i" -lt 40; done
p=$(cat "$D/daemon.pid")
cmp "$D/stock.cmdline" /proc/$p/cmdline
tr '\000' '\n' < "$D/stock.environ" | grep -v '^LD_PRELOAD=' | sort > "$D/env-before"
tr '\000' '\n' < /proc/$p/environ | grep -v '^LD_PRELOAD=' | sort > "$D/env-after"
cmp "$D/env-before" "$D/env-after"
rm -f "$D/env-before" "$D/env-after"
touch "$D/environment-match"
echo ENVIRONMENT_MATCH
sleep 6
ls "$D"/wire-*-tx-0423-*.bin >/dev/null
ls "$D"/wire-*-rx-0424-*.bin >/dev/null
if test -e "$D/user-stop"; then echo STOPPED_BEFORE_ARM; exit 0; fi
kill -0 "$(cat "$D/guardian.pid")"
kill -0 "$(cat "$D/emergency.pid")"
boot=$(cat /proc/sys/kernel/random/boot_id)
echo "BOOT $boot"
touch "$D/scan-started"
printf 'survey\n' > "$D/arm"
echo STARTED
window=$(cat "$D/window"); i=0; result_sent=0
while test "$i" -le "$((window+140))"; do
    test "$boot" = "$(cat /proc/sys/kernel/random/boot_id)" || { echo 'Modem rebooted during scan' >&2; exit 1; }
    printf 'STATUS '; cat "$D/status.json"
    if test "$result_sent" -eq 0 && test -s "$D/scan-tlvs.bin"; then
        printf 'RESULT '; base64 "$D/scan-tlvs.bin" | tr -d '\n'; echo; result_sent=1
    fi
    if test "$(cat "$D/recovery" 2>/dev/null || true)" = recovered; then
        echo 'RECOVERY recovered'
        "$D/restore.sh"
        for task in guardian emergency; do
            p=$(cat "$D/$task.pid")
            if test -r /proc/$p/cmdline && test "$(tr '\000' '\n' < /proc/$p/cmdline | sed -n '2p')" = "$D/$task.sh"; then kill "$p" 2>/dev/null || true; fi
        done
        rm -f /tmp/libcellscan_controlled.so
        rmdir /tmp/mc7510-cellscan-deploy.lock 2>/dev/null || true
        echo DONE
        exit 0
    fi
    sleep 1; i=$((i+1))
done
echo 'Scan recovery remains unverified; device guardians left active' >&2
exit 1
