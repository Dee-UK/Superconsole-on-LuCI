#!/bin/bash
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/ppe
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
baseline="$L/include/linux/sc_ppe_path_before.private.h"
python3 -I "$P/compat/prepare-path-abi.py" --soc "$SC_KERNEL_SOC" --tree "$L" \
    --baseline "$baseline" --receipt "$A/path-source.json"
python3 -I "$P/tests/check_path_abi.py" --tree "$L" --baseline "$baseline" > "$A/path-abi.json"
cp "$P/compat/path-abi-compile.c" "$L/drivers/net/ethernet/mediatek/sc_ppe_path_abi.c"
"$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE '' --disable DEBUG_INFO_BTF
make -C "$L" O="$O" olddefconfig > "$A/configure.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/prepare.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" drivers/net/ethernet/mediatek/sc_ppe_path_abi.o > "$A/compile.log" 2>&1
cp "$O/drivers/net/ethernet/mediatek/sc_ppe_path_abi.o" "$A/path-abi.o"
cp "$O/.config" "$A/kernel.config"
gcc --version > "$A/compiler.txt"
printf '%s\n' "Native $SC_KERNEL_SOC path ABI size/alignment/offset/enum guards pass; no provider, DMA, MMIO, skb or flow operation; exact cohort rebuild required before any future module use" > "$A/BUILD-STATUS.txt"
