#!/bin/bash
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/display/tm1646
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
python3 -I "$P/prepare-driver.py" --soc "$SC_KERNEL_SOC" --tree "$L" --receipt "$A/display-source.json"
cp "$O/.config" "$A/baseline.config"
"$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE '' --disable DEBUG_INFO_BTF \
    --enable AUXDISPLAY --enable LEDS_CLASS --module AUXDISPLAY_TM1646
make -C "$L" O="$O" olddefconfig > "$A/configure.log" 2>&1
grep -qx 'CONFIG_AUXDISPLAY_TM1646=m' "$O/.config"
grep -qx 'CONFIG_LINEDISP=m' "$O/.config"
make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/prepare.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" drivers/auxdisplay/tm1646-gpio.o drivers/auxdisplay/line-display.o > "$A/compile.log" 2>&1
cp "$O/drivers/auxdisplay/tm1646-gpio.o" "$A/native-controller.o"
cp "$O/drivers/auxdisplay/line-display.o" "$A/native-linedisp.o"
cp "$O/.config" "$A/kernel.config"
gcc --version > "$A/compiler.txt"
readelf -p .modinfo "$A/native-controller.o" > "$A/controller-modinfo.txt"
grep -q 'import_ns=LINEDISP' "$A/controller-modinfo.txt"
python3 -I - "$A" <<'PY'
import difflib,json,sys
from pathlib import Path
root=Path(sys.argv[1]);log=(root/'compile.log').read_text()
if 'warning:' in log or 'error:' in log:raise ValueError('native display compile diagnostics require review')
(root/'config.diff').write_text(''.join(difflib.unified_diff((root/'baseline.config').read_text().splitlines(True),(root/'kernel.config').read_text().splitlines(True),fromfile='baseline',tofile='native-display-test')))
(root/'native-proof.json').write_text(json.dumps({'version':1,'native-controller-object':True,'native-linedisp-object':True,'warning-count':0,
 'module-namespace':'LINEDISP','board-binding-selected':False,'driver-loaded':False,'gpio-access':False,
 'product-cohort-changed':False,'hardware-qualified':False},indent=2)+'\n')
PY
printf '%s\n' 'Native TM1646 and Linux line-display objects compile, standard LED/namespace APIs verified; no driver load, GPIO access, board binding or product cohort change.' > "$A/BUILD-STATUS.txt"
