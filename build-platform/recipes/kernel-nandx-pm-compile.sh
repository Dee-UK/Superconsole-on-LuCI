#!/bin/bash
set -euo pipefail
L=/work/source/linux
O=/work/output
A="$SCBUILD_ARTIFACTS"
C=/work/recipe/src/platform/kernel/common/storage/mediatek/nandx-pm
N="$L/drivers/mtd/nandx"
P=/work/nandx-pm-probe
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
python3 -I "$C/check.py" --reference "$N/driver/kernel/driver.c" --no-sanitize --out "$A/nandx-pm-model.json" > "$A/model.log" 2>&1
# Reuse the actual NANDX include configuration and compile only this source file.
cat > "$P/Makefile" <<EOF
include $N/Nandx.mk
obj-y := pm_driver.o
obj-m :=
ccflags-y += -I$N/driver/kernel
EOF
cp "$N/driver/kernel/driver.c" "$P/pm_driver.c"
make -C "$L" O="$O" M="$P" -j"$SCBUILD_JOBS" pm_driver.o > "$A/native-baseline.log" 2>&1
cp "$P/pm_driver.o" "$A/native-baseline.o"
python3 -I "$C/prepare.py" --tree "$L" --receipt "$A/nandx-pm-source.json"
cp "$N/driver/kernel/driver.c" "$P/pm_driver.c"
rm "$P/pm_driver.o"
make -C "$L" O="$O" M="$P" -j"$SCBUILD_JOBS" pm_driver.o > "$A/native-corrected.log" 2>&1
cp "$P/pm_driver.o" "$A/native-corrected.o"
python3 -I - "$A" /work/recipe/src/platform/kernel/common/tools/check-warnings.py <<'PY'
import json,runpy,sys
from pathlib import Path
a=Path(sys.argv[1]);parse=runpy.run_path(sys.argv[2])['parse']
# Kbuild compiles an exact copy in its external-object directory. Map that one
# source file to its canonical identity; retain the unmodified compiler logs.
def diagnostics(name):
    log=(a/name).read_text().replace('/work/nandx-pm-probe/pm_driver.c:',
                                   'drivers/mtd/nandx/driver/kernel/driver.c:')
    return parse(log)[0]
before=diagnostics('native-baseline.log');after=diagnostics('native-corrected.log')
if after-before:raise ValueError('new/increased native NAND diagnostics: '+repr(after-before))
model=json.loads((a/'nandx-pm-model.json').read_text())
(a/'native-nandx-pm.json').write_text(json.dumps({'version':1,'scope':'Native single-driver object/API compilation only',
 'baseline-warning-count':sum(before.values()),'corrected-warning-count':sum(after.values()),
 'new-or-increased-warnings':0,'source-model-cases':model['actual-body-cases'],
 'OOB-queue-failure-release-qualified':model['OOB-queue-leaked-reference-rejected'],
 'ordinary-MTD-write-protection-changed':False,
 'NAND-scope-guards-changed':False,'cohort-or-DT-activation':False,'full-kernel-link-qualified':False,
 'hardware-accessed':False},indent=2)+'\n')
PY
printf '%s\n' 'Shared NANDX checked runtime-PM acquisition and caller error propagation; native baseline/corrected object proof. No new write capability, partition/ECC change, cohort activation or device operation.' > "$A/BUILD-STATUS.txt"
