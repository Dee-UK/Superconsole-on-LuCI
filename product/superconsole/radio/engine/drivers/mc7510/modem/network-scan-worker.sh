#!/bin/sh
# All inputs are generated/validated by the app. No network or radio resets.
set -eu
cd "$1"
mode=$2
rat=$3
budget=$4
case "$mode" in native|complete|accumulate) ;; *) exit 2;; esac
case "$rat" in 0|1|2) ;; *) exit 2;; esac
case "$budget" in ''|*[!0-9]*) exit 2;; esac
test "$budget" -ge 1 && test "$budget" -le 600
umask 077
# Idempotent even if a launch response is lost. Never remove this guard.
mkdir launched 2>/dev/null || exit 0
state() { echo "$*" > state.new; mv state.new state; }
clock() { cut -d . -f1 /proc/uptime; }
if test "$(cat boot-id)" != "$(cat /proc/sys/kernel/random/boot_id)"; then state failed_boot; exit 1; fi
if ! mkdir /tmp/mc7510-cellscan-deploy.lock 2>/dev/null; then state busy; exit 1; fi
touch /tmp/mc7510-cellscan-deploy.lock/native-owner
trap 'rm -f /tmp/mc7510-cellscan-deploy.lock/native-owner; rmdir /tmp/mc7510-cellscan-deploy.lock' EXIT
if test -e /tmp/modemctl-native-scan-unconfirmed; then state unconfirmed; exit 1; fi
for f in /proc/[0-9]*/fd/*; do
 t=$(readlink "$f" 2>/dev/null || true)
 if test "$t" = /dev/ttyCMIPC6; then state busy; exit 1; fi
done
# No SSH stdin dependency: this descriptor stays open until the worker exits.
mkfifo hold
exec 3<>hold
began=$(clock)
end=$((began + budget))
n=0
mask=4
test "$rat" != 1 || mask=128
slots=1
test "$rat" != 0 || slots=2
while test "$n" -lt 120; do
 if test -e stop; then state stopped; exit 0; fi
 if test "$mode" != accumulate && test "$n" -ge "$slots"; then state completed; exit 0; fi
 now=$(clock)
 left=$((end - now))
 if test "$left" -le 0; then state timeout; exit 0; fi
 seconds=10
 if test "$mode" = complete; then seconds=$((left / (slots - n))); fi
 test "$seconds" -le "$left" || seconds=$left
 if test "$seconds" -lt 1; then state timeout; exit 0; fi
 state "running $n $mask"
 phase=$(printf '%03d' "$n")
 phase_start=$(clock)
 rc=0
 ./scan "$mask" "$seconds" stop <&3 > "$phase.pending" 2> "$phase.timing" || rc=$?
 elapsed=$(( $(clock) - phase_start ))
 mv "$phase.pending" "$phase.result"
 echo "$mask $seconds $elapsed $rc" > "$phase.meta.new"
 mv "$phase.meta.new" "$phase.meta"
 # Settled evidence is validated again in Go. Never continue on uncertainty.
 if test "$rc" != 0 || test -e /tmp/modemctl-native-scan-unconfirmed; then state "failed $n"; exit 1; fi
 if ! grep -Eq '^SETTLED [01]$' "$phase.result"; then state "failed $n"; exit 1; fi
 # An unsolicited interrupted result is terminal, but its cause is unknown.
 # Do not compound it with another RAT request or an automatic retry.
 if grep -q '^SETTLED 1$' "$phase.result" && ! grep -q '^FINISH ' "$phase.result"; then
  state modem_interrupted
  exit 0
 fi
 n=$((n + 1))
 if test "$rat" = 0; then
  if test "$mask" = 4; then mask=128; else mask=4; fi
 fi
 if test "$mode" = accumulate; then sleep 1; fi
done
state attempt_limit
