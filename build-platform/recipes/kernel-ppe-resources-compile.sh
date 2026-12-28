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
cp "$O/.config" "$A/baseline.config"
python3 -I "$P/compat/prepare-path-abi.py" --soc "$SC_KERNEL_SOC" --tree "$L" --baseline "$L/include/linux/sc_ppe_path_before.private.h" --receipt "$A/path-abi-source.json"
python3 -I "$P/ccmni/prepare-native-path.py" --soc "$SC_KERNEL_SOC" --tree "$L" --receipt "$A/native-path-source.json"
python3 -I "$P/core/prepare-resources.py" --soc "$SC_KERNEL_SOC" --tree "$L" --receipt "$A/resource-source.json"
"$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE '' --disable DEBUG_INFO_BTF --disable HW_NAT --disable NETFILTER_XT_TARGET_FLOWOFFLOAD --enable MTK_PPE_MDMA --module MTK_PPE_RESOURCE_CORE
make -C "$L" O="$O" olddefconfig > "$A/configure.log" 2>&1
grep -qx 'CONFIG_MTK_PPE_RESOURCE_CORE=m' "$O/.config"
grep -qx 'CONFIG_MTK_PPE_MDMA=y' "$O/.config"
! grep -qE '^CONFIG_(HW_NAT|NETFILTER_XT_TARGET_FLOWOFFLOAD)=[ym]$' "$O/.config"
make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/prepare.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" drivers/net/mediatek-ppe/mtk_ppe_resources.o > "$A/compile.log" 2>&1
cp "$O/drivers/net/mediatek-ppe/mtk_ppe_resources.o" "$A/native-resources.o"
cp "$O/.config" "$A/kernel.config"
gcc --version > "$A/compiler.txt"
readelf -p .modinfo "$A/native-resources.o" > "$A/resource-modinfo.txt"
readelf -sW "$A/native-resources.o" > "$A/resource-symbols.txt"
python3 -I - "$A" <<'PY'
import difflib,json,sys
from pathlib import Path
p=Path(sys.argv[1]);log=(p/'compile.log').read_text()
if 'warning:' in log or 'error:' in log:raise ValueError('resource native diagnostics require review')
(p/'config.diff').write_text(''.join(difflib.unified_diff((p/'baseline.config').read_text().splitlines(True),(p/'kernel.config').read_text().splitlines(True),fromfile='baseline',tofile='resource-qualification')))
(p/'native-proof.json').write_text(json.dumps({'version':1,'native-resource-object':True,'warning-count':0,'candidate-resource-config':'m','legacy-hnat-excluded':True,'provider-registered':False,'mmio-or-dma-operation':False,'full-module-link-qualified':False,'product-cohort-changed':False,'hardware-qualified':False},indent=2)+'\n')
PY
printf '%s\n' 'Native common PPE resource object compiles; inactive offboard candidate, no profile/FOE bind, MMIO/DMA or hardware operation. Module link and full backend integration remain separate.' > "$A/BUILD-STATUS.txt"
