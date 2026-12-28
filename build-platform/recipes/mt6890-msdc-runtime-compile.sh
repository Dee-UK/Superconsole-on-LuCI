#!/bin/bash
# Qualify an ordered common MMC source correction, without assembling firmware.
set -euo pipefail
L=/work/source/linux
O=/work/output
A="$SCBUILD_ARTIFACTS"
M=/work/recipe/src/platform/kernel/common/storage/mediatek
D=drivers/mmc/host/mtk-sd
mkdir -p "$O" "$A"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' SOURCE_DATE_EPOCH=0
export PAHOLE=/nonexistent/pahole
unset CROSS_COMPILE CC CXX LD AS HOSTCC HOSTCXX
test "$(gcc -dumpfullversion)" = 15.2.0
cp /work/source/reference/kernel.config "$O/.config"
"$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE '' --disable DEBUG_INFO_BTF --enable MMC_MTK
make -C "$L" O="$O" olddefconfig > "$A/configure.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/prepare.log" 2>&1
python3 -I "$M/prepare.py" --tree "$L" --receipt "$A/native-mmc-source.json"
compile_mode() {
    local stage=$1 mode=$2
    local flags=()
    if test "$mode" = module; then flags=(KCFLAGS=-DMODULE); fi
    make -C "$L" O="$O" -j"$SCBUILD_JOBS" "${flags[@]}" "$D.o" > "$A/$stage-$mode.log" 2>&1
    cp "$O/$D.o" "$A/$stage-$mode.o"
}
compile_mode baseline builtin
compile_mode baseline module
python3 -I "$M/prepare-runtime-vcore.py" --tree "$L" --receipt "$A/runtime-vcore-source.json"
python3 -I "$M/check-runtime-vcore.py" "$L/$D.c" > "$A/runtime-vcore-callbacks.log" 2>&1
compile_mode runtime builtin
compile_mode runtime module
cp "$O/.config" "$A/kernel.config"
python3 -I - "$A" /work/recipe/src/platform/kernel/common/tools/check-warnings.py <<'PY'
import json,runpy,sys
from pathlib import Path
a=Path(sys.argv[1]);parse=runpy.run_path(sys.argv[2])['parse'];proof={}
for mode in ['builtin','module']:
    before,old=parse((a/('baseline-'+mode+'.log')).read_text())
    after,new=parse((a/('runtime-'+mode+'.log')).read_text())
    if after-before:raise ValueError('new MMC compiler diagnostics: '+repr(new))
    proof[mode]={'baseline':sum(before.values()),'runtime':sum(after.values()),'new-or-increased':[]}
(a/'qualification.json').write_text(json.dumps({'version':1,'compiler-modes':proof,
    'scope':'MT6880/MT6890 native descriptor plus declared non-removable host',
    'hardware-qualified':False,'cohort-published':False,'MT6990-changed':False},indent=2)+'\n')
PY
printf '%s\n' 'Common MT6880/MT6890 native MMC runtime ownership: source, actual callbacks and builtin/module API pass. No diagnostic wait, fixed voltage, board fork, firmware assembly or device operation.' > "$A/BUILD-STATUS.txt"
