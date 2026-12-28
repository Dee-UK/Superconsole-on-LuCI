#!/bin/bash
set -euo pipefail
L=/work/source/linux
O=/work/output
A="$SCBUILD_ARTIFACTS"
C=/work/recipe/src/platform/kernel/common
M="$C/storage/mediatek"
D=drivers/mmc/host/mtk-sd
mkdir -p "$O" "$A"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' SOURCE_DATE_EPOCH=0
export PAHOLE=/nonexistent/pahole
unset CROSS_COMPILE CC CXX LD AS HOSTCC HOSTCXX
test "$(gcc -dumpfullversion)" = 15.2.0
cp /work/config/kernel.config "$O/.config"
"$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE '' --disable DEBUG_INFO_BTF --enable MMC_MTK
make -C "$L" O="$O" olddefconfig > "$A/configure.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/prepare.log" 2>&1
cp "$O/.config" "$A/kernel.config"
python3 -I "$M/check-mt6990.py" --reference "$L/$D.c" \
    --no-sanitize --out "$A/mmc-model.json" > "$A/mmc-model.log" 2>&1
compile_mode() {
    local stage=$1 mode=$2
    local flags=()
    if test "$mode" = module; then flags=(KCFLAGS=-DMODULE); fi
    make -C "$L" O="$O" -j"$SCBUILD_JOBS" "${flags[@]}" "$D.o" > "$A/$stage-$mode.log" 2>&1
    cp "$O/$D.o" "$A/$stage-$mode.o"
}
compile_mode baseline builtin
compile_mode baseline module
python3 -I "$M/prepare-mt6990.py" --tree "$L" --receipt "$A/mmc-source.json"
compile_mode native builtin
compile_mode native module
python3 -I - "$C" "$A" <<'PY'
from pathlib import Path
import json,runpy,sys
c,a=map(Path,sys.argv[1:]);parse=runpy.run_path(str(c/'tools/check-warnings.py'))['parse'];proof={}
for mode in ['builtin','module']:
 before,old=parse((a/('baseline-'+mode+'.log')).read_text());after,new=parse((a/('native-'+mode+'.log')).read_text())
 if after-before:raise ValueError('new/increased native MMC diagnostics: '+repr(new))
 proof[mode]={'baseline-warning-count':sum(before.values()),'native-warning-count':sum(after.values()),'new-or-increased':[]}
(a/'mmc-native-qualification.json').write_text(json.dumps({'version':1,'compiler-modes':proof,
 'full-kernel-link-qualified':False,'native-DT-binding-proof-required':True,'legacy-board-binding-migration-required':True,
 'firmware-admitted':False,'hardware-qualified':False},indent=2)+'\n')
PY
printf '%s\n' 'Common MT6990 native card-supply/pwrseq/resource object/API and model proof only. Linked OF table, complete future cohort, root/signature/recovery and hardware qualification remain separate. Frozen cohorts unchanged.' > "$A/BUILD-STATUS.txt"
