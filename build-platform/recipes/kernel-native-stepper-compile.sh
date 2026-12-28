#!/bin/bash
# Offline API/object check only; no module load, board binding or motor I/O.
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/motor/gpio-phase-stepper
A="$SCBUILD_ARTIFACTS"
L=/work/source/linux
O=/work/output
mkdir -p "$O"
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
python3 -I "$P/prepare-driver.py" --tree "$L" --receipt "$A/stepper-source.json"
cp "$O/.config" "$A/baseline.config"
"$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE '' --disable DEBUG_INFO_BTF \
  --enable GPIOLIB --enable OF --enable MISC_DEVICES --module GPIO_PHASE_STEPPER
make -C "$L" O="$O" olddefconfig > "$A/configure.log" 2>&1
grep -qx 'CONFIG_GPIO_PHASE_STEPPER=m' "$O/.config"
make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/prepare.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" scripts_dtc > "$A/dtc-build.log" 2>&1
SC_DTC="$O/scripts/dtc/dtc" python3 -I "$P/tests/check_contract.py" > "$A/contract-checks.txt" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" drivers/misc/gpio-phase-stepper/gpio-phase-stepper.o > "$A/compile.log" 2>&1
cp "$O/drivers/misc/gpio-phase-stepper/gpio-phase-stepper.o" "$A/native-stepper.o"
cp "$O/.config" "$A/kernel.config"
readelf -p .modinfo "$A/native-stepper.o" > "$A/stepper-modinfo.txt"
python3 -I - "$A" "$SC_KERNEL_SOC" <<'PY'
import json,sys
from pathlib import Path
a=Path(sys.argv[1]); text=(a/'compile.log').read_text()
if 'warning:' in text or 'error:' in text: raise ValueError('stepper compiler diagnostics require review')
(a/'native-proof.json').write_text(json.dumps({'schema':1,'soc':sys.argv[2],
 'native-stepper-object':True,'api-version':1,'warning-count':0,'driver-loaded':False,
 'board-binding-selected':False,'hardware-qualified':False,'product-cohort-changed':False},indent=2)+'\n')
PY
printf '%s\n' 'Common GPIO stepper compiles; no module load, selected board binding, motor access or frozen cohort change.' > "$A/BUILD-STATUS.txt"
