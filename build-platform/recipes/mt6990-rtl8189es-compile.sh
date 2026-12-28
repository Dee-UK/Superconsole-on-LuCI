#!/bin/bash
set -euo pipefail
# Reproduce the accepted common source kernel first; compile a new external
# driver against its actual generated headers and CRC symvers, never old modules.
bash /work/base-recipe/src/build-platform/recipes/mt6990-composed-kernel.sh
R=/work/rtl-tools/src/platform/kernel/common/wireless/rtl8189es
C=/work/rtl-tools/src/platform/kernel/common
A="$SCBUILD_ARTIFACTS"
export KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' SOURCE_DATE_EPOCH=0
python3 -I "$R/test_prepare.py" > /work/rtl-source-tests.raw.txt 2>&1
python3 -I "$C/tools/canonicalize-test-receipt.py" --input /work/rtl-source-tests.raw.txt \
    --output "$A/rtl-source-tests.txt" --policy "$A/rtl-source-test-policy.json"
python3 -I "$R/prepare.py" \
    --upstream /work/rtl-upstream/rtl8189ES_linux-81e7b8939cf2b4ba0a80da6786055ba0dc740362 \
    --patch /work/rtl-port/port.patch --tree /work/rtl-driver \
    --receipt "$A/rtl-source.json"
if ! make -C /work/source/linux O=/work/output M=/work/rtl-driver ARCH=arm64 \
    CONFIG_RTL8189ES=m -j"$SCBUILD_JOBS" modules > "$A/rtl-native-compile.log" 2>&1; then
    tail -60 "$A/rtl-native-compile.log"
    exit 1
fi
cp /work/rtl-driver/8189es.ko "$A/8189es.ko"
python3 -I - <<'PY'
from pathlib import Path
import tarfile,shutil
root=Path('/work/module-closure');root.mkdir()
with tarfile.open('/work/accepted/cohort/modules.tar.gz') as t:t.extractall(root,filter='data')
target=root/'extra/8189es.ko'
if target.exists():raise ValueError('new module would overwrite a native provider')
target.parent.mkdir(parents=True,exist_ok=True)
shutil.copyfile('/work/rtl-driver/8189es.ko',target)
PY
python3 -I "$C/tools/verify-cohort.py" --symvers "$A/Module.symvers" \
    --modules /work/module-closure --kernel-release 6.18.44-sc-mt6990.1 \
    --config "$A/kernel.config" --output "$A/rtl-module-cohort.json"
python3 -I - "$R" "$A" <<'PY'
import json,runpy,sys
from pathlib import Path
r,a=map(Path,sys.argv[1:]);api=runpy.run_path(str(r/'prepare.py'));lock=json.loads((r/'source.lock.json').read_text())
root=Path('/work/rtl-driver');up=Path('/work/rtl-upstream')/lock['upstream']['member-prefix'].rstrip('/')
original=api['inventory'](up);compiled=api['inventory'](root)
selected={name:compiled.get(name) for name in original}
if api['SOURCE']['identity'](selected)!=lock['ported-inventory-sha256']:
    raise ValueError('driver compilation changed a pinned source file')
report=json.loads((a/'rtl-module-cohort.json').read_text())
if report['module_count']!=111 or len([row for row in report['modules'] if row['name']=='8189es'])!=1:
    raise ValueError('complete native-provider module inventory differs')
log=(a/'rtl-native-compile.log').read_text()
receipt={'version':1,'kernel-release':'6.18.44-sc-mt6990.1',
    'matching-native-generated-headers-and-crc-symvers':True,
    'source-inventory-unchanged-through-compilation':True,
    'warning-lines':[line for line in log.splitlines() if 'warning:' in line],
    'scope':'Native API/compiler and complete 111-module provider closure; baseline 110-module archive remains unchanged',
    'firmware-assembly-admitted':False,'hardware-qualified':False,'deployment-authorised':False}
(a/'rtl-compile-scope.json').write_text(json.dumps(receipt,indent=2)+'\n')
if receipt['warning-lines']:raise ValueError('new driver diagnostics require source review')
PY
printf '%s\n' 'Additional RTL8189ES exact-cohort native API/compiler gate only; external driver is not included in baseline modules.tar.gz or features.json.' \
 'Factory calibration and accepted cfg80211 lifecycle/identity/telemetry repairs remain mandatory before any ER701 firmware selection.' > "$A/RTL-BUILD-STATUS.txt"
