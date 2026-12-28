#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/mt6890
C=/work/recipe/src/platform/kernel/common
L=/work/source/linux
O=/work/output
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A" "$O"
mv /work/source/linux-6.12.112 "$L"
python3 -I "$R/recipe/compose-bsp.py" --tree "$L" --reference /work/reference/linux --receipt "$A/bsp-composition.json"
python3 -I "$R/recipe/prepare-reference.py" --tree "$L" --donor /work/donor --receipts "$A"
python3 -I "$R/recipe/reconcile-mac-identity.py" --tree "$L" --receipt "$A/mac-identity.json"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' KBUILD_BUILD_VERSION=1
export SOURCE_DATE_EPOCH=0 PAHOLE=/nonexistent/pahole
unset CROSS_COMPILE CC CXX LD AS HOSTCC HOSTCXX
test "$(uname -m)" = aarch64
test "$(gcc -dumpfullversion)" = 15.2.0
cp /work/reference/reference/kernel.config "$O/.config"
"$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE '' --disable DEBUG_INFO_BTF
make -C "$L" O="$O" olddefconfig > "$A/configure.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" drivers/misc/mediatek/ethernet/mtk_eth_soc.o > "$A/baseline-compile.log" 2>&1
cp "$O/drivers/misc/mediatek/ethernet/mtk_eth_soc.o" "$A/baseline-mac.o"
python3 -I "$R/recipe/reconcile-static-macs.py" --tree "$L" --receipt "$A/static-mac-source.json"
python3 -I "$R/tests/check_static_macs.py" --tree "$L" --no-sanitize > "$A/static-mac-boundaries.txt"
make -C "$L" O="$O" -j"$SCBUILD_JOBS" drivers/misc/mediatek/ethernet/mtk_eth_soc.o > "$A/candidate-compile.log" 2>&1
cp "$O/drivers/misc/mediatek/ethernet/mtk_eth_soc.o" "$A/native-mac.o"
cp "$O/.config" "$A/kernel.config"
gcc --version > "$A/compiler.txt"
python3 -I - "$C" "$A" <<'PY'
import hashlib,json,runpy,sys
from pathlib import Path
c,a=map(Path,sys.argv[1:]);parse=runpy.run_path(str(c/'tools/check-warnings.py'))['parse']
baseline,old=parse((a/'baseline-compile.log').read_text());candidate,seen=parse((a/'candidate-compile.log').read_text())
added=candidate-baseline
report={'version':1,'baseline-warning-count':sum(baseline.values()),'candidate-warning-count':sum(candidate.values()),'new-or-increased':[dict(seen[k],count=v) for k,v in added.items()],'same-config-for-both-objects':True,'object-source':json.loads((a/'static-mac-source.json').read_text()),'native-topology-object':True,'full-module-or-kernel-link':False,'hardware-qualified':False,'deployment-authorised':False}
(a/'native-proof.json').write_text(json.dumps(report,indent=2)+'\n')
if added:raise ValueError('native MAC diagnostics require review')
PY
printf '%s\n' 'Native declared fixed-link/direct-PHY MAC topology compiled; actual callbacks and reference/defer tests pass; no new warnings. No linked cohort, DT deployment or hardware qualification.' > "$A/BUILD-STATUS.txt"
