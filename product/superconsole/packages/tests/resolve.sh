#!/bin/sh
# Package dependency model demonstration (design 08 §1, revision 2).
#
# Runs inside the scbuild VM. Uses apk-tools-static 3.0.9 taken from the pinned
# alpine-3.24-gcc15 apkset already in the VM CAS; downloads nothing. Builds empty
# packages carrying exactly the designed metadata, indexes them and checks resolution,
# installation, exclusivity, independent upgrade and file-ownership refusal in scratch
# roots. Prints PASS/FAIL per case and exits non-zero on any failure.
#
#   sh resolve.sh /build/scratch/pkgdemo-<stamp>
# Or SC_APK_TOOL=/absolute/SDK/apk in an existing offline worker: usermode fixtures.
set -eu
W=${1:?scratch directory}
HERE=$(cd "$(dirname "$0")" && pwd)
APKSET=/build/cache/cas/4d/4dad0c401beb07a66870d054e9b8fedf1c9f193efff040f465ffc7b2d4361315
mkdir -p "$W" && cd "$W"
if [ -n "${SC_APK_TOOL:-}" ]; then
  test -x "$SC_APK_TOOL"
  APK="$SC_APK_TOOL"
else
  [ -x apk ] || { tar -xOf "$APKSET" apks/apk-tools-static-3.0.9-r0.apk | tar -xzf - sbin/apk.static 2>/dev/null; mv sbin/apk.static apk; }
  APK="$W/apk"
fi
"$APK" --version
mkdir -p repo files
fail=0
pass() { echo "PASS $1"; }
bad() { echo "FAIL $1"; fail=1; }

# mk NAME VERSION ARCH "DEPENDS" "PROVIDES" [FILE]
mk() {
  d="files/$1-$2"; rm -rf "$d"; mkdir -p "$d/usr/share/sc-demo"
  echo "$1 $2" > "$d/usr/share/sc-demo/$1"
  if [ -n "${6:-}" ]; then mkdir -p "$d/$(dirname "$6")"; echo "$1" > "$d/$6"; fi
  n=$1 v=$2 a=$3 dep=$4 prov=$5
  set -- -I "name:$n" -I "version:$v" -I "arch:$a" -I "description:demo" -I "license:none" -I "origin:$n"
  [ -n "$dep" ] && set -- "$@" -I "depends:$dep"
  [ -n "$prov" ] && set -- "$@" -I "provides:$prov"
  fakeroot "$APK" mkpkg "$@" --files "$d" -o "repo/$n-$v.apk"
}
index() { fakeroot "$APK" mkndx --allow-untrusted -o repo/packages.adb repo/*.apk >/dev/null; }
# apk runs as uid 0 inside a user namespace (bubblewrap is the VM's only permitted userns
# path), so package ownership and modes apply without real root on the VM.
fakeroot() {
  if [ -n "${SC_APK_TOOL:-}" ]; then "$@"
  else bwrap --bind / / --dev /dev --proc /proc --unshare-user --uid 0 --gid 0 "$@"; fi
}
apkr() {
  r=$1; shift; usermode=""
  if [ -n "${SC_APK_TOOL:-}" ]; then
    for arg in "$@"; do case "$arg" in add) usermode=--usermode;; esac; done
  fi
  fakeroot "$APK" --root "$r" $usermode --allow-untrusted --no-network --no-cache --repository "$W/repo/packages.adb" "$@"
}
newroot() {
  rm -rf "$1"; mkdir -p "$1"
  if [ -n "${SC_APK_TOOL:-}" ]; then "$APK" --root "$1" --usermode --initdb add >/dev/null
  else fakeroot "$APK" --root "$1" --initdb add >/dev/null; fi
}

A=aarch64
# Stand-ins for the OpenWrt feed packages the design depends on.
for n in libc luci-base rpcd rpcd-mod-ucode ucode-mod-fs ucode-mod-ubus ucode-mod-uci netifd firewall4; do
  mk "$n" 1.0-r0 noarch "" ""
done
mk superconsole 1.0.0-r0 noarch "luci-app-superconsole superconsole-core superconsole-radiod superconsole-device" ""
mk luci-app-superconsole 1.0.0-r0 noarch "luci-base superconsole-core~1.0" ""
mk luci-theme-superconsole 1.0.0-r0 noarch "luci-base" ""
mk superconsole-core 1.0.0-r0 noarch "rpcd rpcd-mod-ucode ucode-mod-fs ucode-mod-ubus ucode-mod-uci netifd firewall4 superconsole-radio-api-v3" ""
mk superconsole-radiod 1.0.0-r0 $A "libc" "superconsole-radio-api-v3=1.0.0-r0"
mk superconsole-platform-mt6890 1.0.0-r0 $A "libc" ""
mk superconsole-platform-mt6990 1.0.0-r0 $A "libc" ""
mk superconsole-platform-legacy-mc7510 1.0.0-r0 $A "libc" ""
mk superconsole-device-y5-210mu 1.0.0-r0 noarch "superconsole-platform-mt6890" "superconsole-device superconsole-device-slot=1" etc/superconsole/device.json
mk superconsole-device-e5-250ma 1.0.0-r0 noarch "superconsole-platform-mt6890" "superconsole-device superconsole-device-slot=1" etc/superconsole/device.json
mk superconsole-device-er701 1.0.0-r0 noarch "superconsole-platform-mt6990" "superconsole-device superconsole-device-slot=1" etc/superconsole/device.json
mk superconsole-device-mc7510 1.0.0-r0 noarch "superconsole-platform-legacy-mc7510" "superconsole-device superconsole-device-slot=1" etc/superconsole/device.json
mk superconsole-diagnostics 1.0.0-r0 noarch "luci-app-superconsole" ""
index

R="$W/root-e5"; newroot "$R"
# 1. Full product with one device profile resolves and installs the right platform only.
if apkr "$R" --arch $A add superconsole superconsole-device-e5-250ma >log1 2>&1; then
  inst=$(apkr "$R" info 2>/dev/null | sort | tr '\n' ' ')
  case "$inst" in *superconsole-platform-mt6890*) ;; *) bad "1 platform-mt6890 missing"; esac
  case "$inst" in *platform-mt6990*|*legacy-mc7510*|*device-er701*|*device-y5*) bad "1 unrelated platform/device installed";; esac
  [ "$fail" = 0 ] && pass "1 superconsole + e5 profile installs: $inst"
else bad "1 install failed: $(tail -3 log1)"; fi

# 2. A second device profile is refused at resolution time, leaving nothing installed.
before2=$(apkr "$R" info 2>/dev/null | sort)
if apkr "$R" --arch $A add superconsole-device-er701 >log2 2>&1; then bad "2 second device profile was accepted"
elif [ "$(apkr "$R" info 2>/dev/null | sort)" != "$before2" ]; then bad "2 refused but left a partial install: $(printf '%s\n%s\n' "$before2" "$(apkr "$R" info 2>/dev/null | sort)" | sort | uniq -u | tr '\n' ' ')"
elif grep -q 'trying to overwrite' log2; then bad "2 refused only at file extraction, not resolution"
else pass "2 second device profile refused at resolution, nothing installed: $(grep -m1 -i -E 'unable|conflict' log2)"; fi

# 3. Meta package without a device profile does not silently pick one.
R3="$W/root-nodev"; newroot "$R3"
if apkr "$R3" --arch $A add superconsole >log3 2>&1; then
  picked=$(apkr "$R3" info 2>/dev/null | grep superconsole-device- || true)
  echo "NOTE 3 apk selected a provider on its own: $picked"
  bad "3 meta install without device profile must not choose a device"
else pass "3 meta without device profile refused: $(grep -m1 -i -E 'provid|unable|error' log3 || tail -1 log3)"; fi

# 4. Independent radio engine upgrade touches only superconsole-radiod.
mk superconsole-radiod 1.1.0-r0 $A "libc" "superconsole-radio-api-v3=1.1.0-r0"; index
before=$(apkr "$R" info -v 2>/dev/null | sort)
if apkr "$R" --arch $A upgrade >log4 2>&1; then
  after=$(apkr "$R" info -v 2>/dev/null | sort)
  changed=$(printf '%s\n%s\n' "$before" "$after" | sort | uniq -u | sed 's/-[0-9].*//' | sort -u | tr '\n' ' ')
  [ "$changed" = "superconsole-radiod " ] && pass "4 upgrade changed only: $changed" || bad "4 upgrade changed: $changed"
else bad "4 upgrade failed: $(tail -3 log4)"; fi

# 5. UI minor release requires the matching core minor release and pulls it.
mk superconsole-core 1.1.0-r0 noarch "rpcd rpcd-mod-ucode ucode-mod-fs ucode-mod-ubus ucode-mod-uci netifd firewall4 superconsole-radio-api-v3" ""
mk luci-app-superconsole 1.1.0-r0 noarch "luci-base superconsole-core~1.1" ""; index
if apkr "$R" --arch $A add luci-app-superconsole=1.1.0-r0 >log5 2>&1 && apkr "$R" info -v 2>/dev/null | grep -q '^superconsole-core-1.1.0-r0'; then
  pass "5 UI 1.1 pulled core 1.1"
else bad "5 UI/core lockstep: $(tail -3 log5)"; fi

# 6. A radio engine without the required API is refused.
mk superconsole-radiod 2.0.0-r0 $A "libc" "superconsole-radio-api-v4=2.0.0-r0"; index
if apkr "$R" --arch $A add superconsole-radiod=2.0.0-r0 >log6 2>&1; then bad "6 incompatible radio API accepted"
else pass "6 radio API 4 refused while core needs 3"; fi
rm -f repo/superconsole-radiod-2.0.0-r0.apk; index

# 7. File ownership. apk 3.0.9 reports an overwrite at install time but still registers
#    the package, so collisions are refused before publication by ownership.py.
dumpall() { rm -rf dumps; mkdir dumps; for f in repo/*.apk; do b=$(basename "$f" .apk); fakeroot "$APK" adbdump "$f" > "dumps/$b.txt"; done; }
dumpall
if python3 -I "$HERE/ownership.py" dumps >log7a 2>&1; then pass "7a designed package set has no ownership collision (device profiles share a path only within their exclusive slot)"
else bad "7a designed set: $(cat log7a)"; fi
mk superconsole-rogue 1.0.0-r0 noarch "" "" etc/superconsole/device.json; index; dumpall
if python3 -I "$HERE/ownership.py" dumps >log7b 2>&1; then bad "7b rogue collision not detected by build-time check"
else pass "7b build-time check refuses: $(grep -m1 COLLISION log7b)"; fi
R7="$W/root-rogue"; newroot "$R7"
apkr "$R7" --arch $A add superconsole superconsole-device-e5-250ma >/dev/null 2>&1
apkr "$R7" --arch $A add superconsole-rogue >log7c 2>&1 || true
if apkr "$R7" info 2>/dev/null | grep -qx superconsole-rogue; then echo "NOTE 7c observed: apk printed '$(grep -m1 'trying to overwrite' log7c)' yet registered superconsole-rogue as installed"; fi
rm -f repo/superconsole-rogue-1.0.0-r0.apk; index

# 8. Removing the radio engine alone does not remove it while the product needs it.
#    (apk updates the world, keeps the package and names the dependants.)
apkr "$R" del superconsole-radiod >log8 2>&1 || true
if apkr "$R" info 2>/dev/null | grep -qx superconsole-radiod && grep -q 'not removed due to' log8; then
  pass "8 radiod kept: $(grep -A2 'not removed due to' log8 | tr -s ' \n' ' ')"
else bad "8 radiod removed under the product: $(cat log8)"; fi
apkr "$R" add superconsole-radiod >/dev/null 2>&1 || true

echo "result: $([ $fail = 0 ] && echo PASS || echo FAIL)"
exit $fail
