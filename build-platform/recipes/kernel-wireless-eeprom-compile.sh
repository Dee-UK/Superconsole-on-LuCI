#!/bin/bash
set -euo pipefail
W=/work/recipe/src/platform/kernel/common/wireless
A="$SCBUILD_ARTIFACTS"
L=/work/source/linux
O=/work/output
mkdir -p "$A" "$O"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' SOURCE_DATE_EPOCH=0
export PAHOLE=/nonexistent/pahole
unset CROSS_COMPILE CC CXX LD AS HOSTCC HOSTCXX
test "$(uname -m)" = aarch64
test "$(gcc -dumpfullversion)" = 15.2.0
case "$SC_KERNEL_SOC" in
    mt6890) cp /work/source/reference/kernel.config "$O/.config" ;;
    mt6990) cp /work/source/artifacts/verified-kernel3/kernel.config "$O/.config" ;;
    *) exit 1 ;;
esac
python3 -I "$W/prepare-eeprom.py" --soc "$SC_KERNEL_SOC" --tree "$L" --receipt "$A/wireless-source.json"
"$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE '' --disable DEBUG_INFO_BTF
make -C "$L" O="$O" olddefconfig > "$A/configure.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/prepare.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" drivers/net/wireless/mediatek/mt76/eeprom.o \
    drivers/net/wireless/mediatek/mt76/mt7915/eeprom.o > "$A/compile.log" 2>&1
cp "$O/drivers/net/wireless/mediatek/mt76/eeprom.o" "$A/mt76-eeprom.o"
cp "$O/drivers/net/wireless/mediatek/mt76/mt7915/eeprom.o" "$A/mt7915-eeprom.o"
cp "$O/.config" "$A/kernel.config"
gcc --version > "$A/compiler.txt"
printf '%s\n' "Actual $SC_KERNEL_SOC native mt76/mt7915 objects compiled; object gate only, no complete kernel/module cohort or deployment" > "$A/BUILD-STATUS.txt"
