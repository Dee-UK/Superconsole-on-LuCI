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
    mt6890) cp /work/source/reference/kernel.config "$O/.config"; nft=net/netfilter/nft_flow_offload.o ;;
    mt6990) cp /work/source/artifacts/verified-kernel3/kernel.config "$O/.config"; nft=net/netfilter/nf_flow_table_path.o ;;
    *) exit 1 ;;
esac
"$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE '' --disable DEBUG_INFO_BTF
make -C "$L" O="$O" olddefconfig > "$A/baseline-configure.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/baseline-prepare.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" drivers/misc/mediatek/ccmni/ccmni.o "$nft" > "$A/baseline-compile.log" 2>&1
cp "$O/.config" "$A/baseline.config"
cp "$O/drivers/misc/mediatek/ccmni/ccmni.o" "$A/baseline-ccmni.o"
cp "$O/$nft" "$A/baseline-nft-path.o"
python3 -I "$P/compat/prepare-path-abi.py" --soc "$SC_KERNEL_SOC" --tree "$L" \
    --baseline "$L/include/linux/sc_ppe_path_before.private.h" --receipt "$A/path-abi-source.json"
python3 -I "$P/ccmni/prepare-native-path.py" --soc "$SC_KERNEL_SOC" --tree "$L" --receipt "$A/native-path-source.json"
# Only the offboard test configuration changes. No accepted product config,
# live provider, device or frozen Alpha input is changed.
"$L/scripts/config" --file "$O/.config" --disable HW_NAT --disable NETFILTER_XT_TARGET_FLOWOFFLOAD --enable MTK_PPE_MDMA
make -C "$L" O="$O" olddefconfig > "$A/candidate-configure.log" 2>&1
grep -qx 'CONFIG_MTK_PPE_MDMA=y' "$O/.config"
! grep -qE '^CONFIG_(HW_NAT|NETFILTER_XT_TARGET_FLOWOFFLOAD)=[ym]$' "$O/.config"
make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/candidate-prepare.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" drivers/misc/mediatek/ccmni/ccmni.o "$nft" > "$A/candidate-compile.log" 2>&1
cp "$O/.config" "$A/candidate.config"
cp "$O/drivers/misc/mediatek/ccmni/ccmni.o" "$A/native-ccmni.o"
cp "$O/$nft" "$A/native-nft-path.o"
gcc --version > "$A/compiler.txt"
python3 -I "$P/tests/check_path_abi.py" --tree "$L" --baseline "$L/include/linux/sc_ppe_path_before.private.h" > "$A/path-abi.json"
python3 -I - "$A" <<'PY'
import difflib,json,re,sys
from pathlib import Path
root=Path(sys.argv[1]);before=(root/'baseline-compile.log').read_text();after=(root/'candidate-compile.log').read_text()
# Compare normalized source/type/signature counts; no blanket warning suppression.
def warnings(text):
    rows={}
    for line in text.splitlines():
        if 'warning:' not in line: continue
        line=re.sub(r':\d+:\d+:',':LINE:',line)
        rows[line]=rows.get(line,0)+1
    return rows
b=warnings(before);a=warnings(after);new={k:v for k,v in a.items() if v>b.get(k,0)}
if new: raise ValueError('new/increased native CCMNI/path warnings: '+repr(new))
(root/'config.diff').write_text(''.join(difflib.unified_diff((root/'baseline.config').read_text().splitlines(True),(root/'candidate.config').read_text().splitlines(True),fromfile='baseline',tofile='native-mdma-path')))
(root/'native-proof.json').write_text(json.dumps({'version':1,'native-ccmni-object':True,'native-nft-path-object':True,
 'baseline-warnings':sum(b.values()),'candidate-warnings':sum(a.values()),'new-or-increased-warnings':new,
 'legacy-hnat-disabled-only-in-offboard-candidate':True,'net-device-ops-layout-unchanged':True,
 'provider-enabled':False,'ring-or-mmio-operation':False,'product-cohort-changed':False,'hardware-qualified':False},indent=2)+'\n')
PY
printf '%s\n' 'Native CCMNI/nft terminal path objects compiled; same-layout path ABI gates passed; legacy HNAT excluded only in offboard test config. No active PPE, ring/MMIO, product cohort or hardware operation.' > "$A/BUILD-STATUS.txt"
