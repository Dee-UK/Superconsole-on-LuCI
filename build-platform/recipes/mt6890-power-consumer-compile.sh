#!/bin/bash
set -euo pipefail
L=/work/source/linux
O=/work/output
A="$SCBUILD_ARTIFACTS"
C=/work/recipe/src/platform/kernel/common/power/consumer
D=drivers/soc/mediatek/mtk-scpsys-bringup
mkdir -p "$O" "$A"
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
python3 -I "$C/check.py" --reference "$L/$D.c" --no-sanitize --out "$A/power-consumer-model.json" > "$A/power-consumer-model.log" 2>&1
python3 -I "$C/prepare.py" --tree "$L" --receipt "$A/power-consumer-source.json"
# Direct object proof does not activate every inherited matching DT consumer.
make -C "$L" O="$O" -j"$SCBUILD_JOBS" "$D.o" > "$A/native-builtin.log" 2>&1
cp "$O/$D.o" "$A/native-builtin.o"
make -C "$L" O="$O" -j"$SCBUILD_JOBS" KCFLAGS=-DMODULE "$D.o" > "$A/native-module.log" 2>&1
cp "$O/$D.o" "$A/native-module.o"
python3 -I - "$A" "$C" <<'PY'
from pathlib import Path
import json,runpy,sys
a,c=map(Path,sys.argv[1:]);parse=runpy.run_path(str(c.parents[1]/'tools/check-warnings.py'))['parse']
for mode in ['builtin','module']:
 counts,details=parse((a/('native-'+mode+'.log')).read_text())
 if counts:raise ValueError('native power-consumer diagnostics: '+repr(details))
(a/'native-power-qualification.json').write_text(json.dumps({'version':1,'native-object-modes':['builtin','module'],
 'warnings':0,'full-kernel-link-qualified':False,'kbuild-selection-changed':False,
 'cohort-selection-changed':False,'hardware-qualified':False},indent=2)+'\n')
PY
printf '%s\n' 'Opt-in native power-domain consumer source/error/lifetime and direct object/API proof. Not selected in Kbuild or any cohort. No DT activation, power sequence change or hardware operation.' > "$A/BUILD-STATUS.txt"
