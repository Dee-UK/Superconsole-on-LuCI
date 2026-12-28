#!/bin/bash
set -euo pipefail
umask 022
R=/work/recipe/src/platform/kernel/mt6890
L=/work/source/linux-6.12.112
O=/work/output
A="$SCBUILD_ARTIFACTS"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=mt6890-k1
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' SOURCE_DATE_EPOCH=0
unset CROSS_COMPILE CC CXX LD AS HOSTCC HOSTCXX
test "$(gcc -dumpfullversion)" = 15.2.0
mkdir -p "$O" "$A"
python3 -I "$R/recipe/complete-memory.py" --kernel "$L" --donor /work/donor --receipt "$A/memory-closure.json"
make -C "$L" O="$O" KCONFIG_ALLCONFIG="$R/config/k1-compile.config" allnoconfig
# Verify these were selected, rather than silently compiling an empty subsystem.
grep -qx 'CONFIG_NET=y' "$O/.config"
grep -qx 'CONFIG_ARCH_MEDIATEK=y' "$O/.config"
grep -qx 'CONFIG_MTK_EMI=m' "$O/.config"
grep -qx 'CONFIG_MTK_DRAMC=m' "$O/.config"
make -C "$L" O="$O" -j"$SCBUILD_JOBS" Image.gz modules
for module in emi emi-mpu emi-fake-eng mtk_dramc; do
    test -s "$O/drivers/memory/mediatek/$module.ko"
done
cp "$O/.config" "$A/kernel.config"
cp "$O/Module.symvers" "$O/System.map" "$A/"
cp "$O/arch/arm64/boot/Image.gz" "$A/"
(cd "$O"; find drivers/memory/mediatek -name '*.ko' -print0 | sort -z |
    tar --null -T - --mtime=@0 --owner=0 --group=0 --numeric-owner -czf "$A/memory-modules.tar.gz")
make -s -C "$L" O="$O" kernelrelease > "$A/kernel.release"
gcc --version > "$A/compiler.txt"
printf '%s\n' 'K1 generic kernel and memory modules: PASS' \
    'E5/Y5 board configuration: NOT QUALIFIED' 'K2-K7 BSP reconciliation: PENDING' \
    'Firmware assembly: NOT PERFORMED' 'Hardware qualification: NOT PERFORMED' > "$A/BUILD-STATUS.txt"
