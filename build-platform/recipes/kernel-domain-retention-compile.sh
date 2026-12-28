#!/bin/bash
set -euo pipefail
L=/work/source/linux
O=/work/output
A="$SCBUILD_ARTIFACTS"
C=/work/recipe/src/platform/kernel/common
P="$C/power/consumer"
D=drivers/pmdomain/mediatek/mtk-genpd-consumer
mkdir -p "$O" "$A"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' SOURCE_DATE_EPOCH=0
export PAHOLE=/nonexistent/pahole
unset CROSS_COMPILE CC CXX LD AS HOSTCC HOSTCXX
test "$(gcc -dumpfullversion)" = 15.2.0
case "$SC_KERNEL_SOC" in
    mt6890) cp /work/source/reference/kernel.config "$O/.config" ;;
    mt6990) cp /work/config/kernel.config "$O/.config" ;;
    *) exit 1 ;;
esac
python3 -I "$P/prepare-native.py" --tree "$L" --soc "$SC_KERNEL_SOC" --receipt "$A/domain-retention-source.json"
python3 -I "$P/check.py" --native-reference "$L/$D.c" --no-sanitize \
    --out "$A/domain-retention-model.json" > "$A/domain-retention-model.log" 2>&1
"$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE '' --disable DEBUG_INFO_BTF \
    --enable PM --enable PM_GENERIC_DOMAINS --enable MTK_GENPD_CONSUMER
make -C "$L" O="$O" olddefconfig > "$A/configure.log" 2>&1
grep -qx CONFIG_MTK_GENPD_CONSUMER=y "$O/.config"
make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/prepare.log" 2>&1
cp "$O/.config" "$A/kernel.config"
make -C "$L" O="$O" -j"$SCBUILD_JOBS" "$D.o" > "$A/native-builtin.log" 2>&1
cp "$O/$D.o" "$A/native-builtin.o"
make -C "$L" O="$O" -j"$SCBUILD_JOBS" KCFLAGS=-DMODULE "$D.o" > "$A/native-module.log" 2>&1
cp "$O/$D.o" "$A/native-module.o"
python3 -I - "$A" "$C" <<'PY'
from pathlib import Path
import json,runpy,sys
a,c=map(Path,sys.argv[1:]);parse=runpy.run_path(str(c/'tools/check-warnings.py'))['parse']
for mode in ['builtin','module']:
 counts,details=parse((a/('native-'+mode+'.log')).read_text())
 if counts:raise ValueError('native domain-consumer diagnostics: '+repr(details))
(a/'domain-retention-native-api.json').write_text(json.dumps({'version':1,
 'native-object-modes':['builtin','module-compile-api-only'],'warnings':0,
 'default-selected':False,'complete-module-loader-ABI-qualified':False,
 'full-kernel-link-qualified':False,'DT-activation-qualified':False,
 'runtime-binding-proven':False,'system-suspend-qualified':False,'hardware-qualified':False},indent=2)+'\n')
PY
printf '%s\n' 'Owned common native genpd lifetime consumer, explicit DT selection required. Builtin and module API compilation only; no full link, device activity or frozen cohort change.' > "$A/BUILD-STATUS.txt"
