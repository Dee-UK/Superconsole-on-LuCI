#!/bin/bash
set -euo pipefail
L=/work/source/linux
O=/work/output
A="$SCBUILD_ARTIFACTS"
C=/work/recipe/src/platform/kernel/common/boot-control/nandx
N="$L/drivers/mtd/nandx"
P=/work/nandx-ab0-probe
mkdir -p "$O" "$A" "$P"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' SOURCE_DATE_EPOCH=0
export PAHOLE=/nonexistent/pahole
unset CROSS_COMPILE CC CXX LD AS HOSTCC HOSTCXX
test "$(gcc -dumpfullversion)" = 15.2.0
cp /work/source/reference/kernel.config "$O/.config"
"$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE '' --disable DEBUG_INFO_BTF
make -C "$L" O="$O" olddefconfig > "$A/configure.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/prepare.log" 2>&1
cp "$O/.config" "$A/kernel.config"
python3 -I "$C/check.py" --no-sanitize --out "$A/nandx-ab0-model.json" > "$A/model.log" 2>&1
cat > "$P/Makefile" <<EOF
include $N/Nandx.mk
obj-y := ab0_core.o
obj-m :=
ccflags-y += -I$N/core
EOF
cp "$N/core/core_io.c" "$P/ab0_core.c"
make -C "$L" O="$O" M="$P" -j"$SCBUILD_JOBS" ab0_core.o > "$A/native-baseline.log" 2>&1
cp "$P/ab0_core.o" "$A/native-baseline.o"
python3 -I "$C/prepare.py" --tree "$L" --receipt "$A/nandx-ab0-source.json"
cp "$N/core/core_io.c" "$P/ab0_core.c"
rm "$P/ab0_core.o"
make -C "$L" O="$O" M="$P" -j"$SCBUILD_JOBS" ab0_core.o > "$A/native-preflight.log" 2>&1
cp "$P/ab0_core.o" "$A/native-preflight.o"
nm "$P/ab0_core.o" | awk '$2 == "T" && $3 == "nandx_lk_ab0_read_bank" { found=1 } END { exit !found }'
python3 -I - "$A" /work/recipe/src/platform/kernel/common/tools/check-warnings.py <<'PY'
import json,runpy,sys
from pathlib import Path
a=Path(sys.argv[1]);parse=runpy.run_path(sys.argv[2])['parse']
def diagnostics(name):
    return parse((a/name).read_text().replace('/work/nandx-ab0-probe/ab0_core.c:',
                                            'drivers/mtd/nandx/core/core_io.c:'))[0]
before=diagnostics('native-baseline.log');after=diagnostics('native-preflight.log')
if after-before:raise ValueError('new/increased NAND preflight diagnostics: '+repr(after-before))
model=json.loads((a/'nandx-ab0-model.json').read_text())
(a/'native-nandx-ab0.json').write_text(json.dumps({'version':1,'scope':'Native NAND core object/API compilation only',
 'baseline-warning-count':sum(before.values()),'preflight-warning-count':sum(after.values()),
 'new-or-increased-warnings':0,'source-model-cases':model['actual-body-cases'],
 'unsafe-controls-rejected':model['unsafe-controls-rejected'],'native-read-function-present':True,
 'write-guards-MTD-flags-Kconfig-DT-unchanged':True,'native-transport-writer-implemented':False,
 'full-kernel-link-qualified':False,'cohort-or-DT-activation':False,'hardware-accessed':False},indent=2)+'\n')
PY
printf '%s\n' 'Internal read-only boot-record NAND preflight: baseline/native core object proof; no writer, DT/cohort activation or device operation.' > "$A/BUILD-STATUS.txt"
