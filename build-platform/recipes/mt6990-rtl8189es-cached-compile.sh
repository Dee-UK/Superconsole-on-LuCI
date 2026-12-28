#!/bin/bash
set -euo pipefail
K=/work/recipe/src/platform/kernel
C="$K/common"
R="$C/wireless/rtl8189es"
A="$SCBUILD_ARTIFACTS"
M="$K/mt6990/cohorts/er701-source-1.json"
REF=/work/reference/cohort
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' SOURCE_DATE_EPOCH=0
export PAHOLE=/nonexistent/pahole
unset CROSS_COMPILE CC CXX LD AS HOSTCC HOSTCXX
test "$(gcc -dumpfullversion)" = 15.2.0
python3 -I "$C/tools/verify-artifacts.py" "$M" "$REF" > "$A/native-cohort-admission.json"
python3 -I "$C/tools/verify-module-build-cache.py" --source /work/source/linux \
    --output /work/output --source-receipt /work/proof/source-composition.json \
    --manifest /work/proof/module-cache.json --cohort "$M" --report "$A/module-cache-admission.json"
python3 -I "$R/test_prepare.py" > /work/rtl-source-tests.raw.txt 2>&1
python3 -I "$C/tools/canonicalize-test-receipt.py" --input /work/rtl-source-tests.raw.txt \
    --output "$A/rtl-source-tests.txt" --policy "$A/rtl-source-test-policy.json"
candidate=/work/rtl-driver
case "${SC_RTL_PRODUCT:-0}" in
0) ;;
1) test "${SC_RTL_STACK:-0}" = 1 ;;
*) printf '%s\n' 'Unsupported RTL product selection' >&2; exit 1 ;;
esac
case "${SC_RTL_STACK:-0}" in
0) ;;
1) test "${SC_RTL_CALIBRATION:-0}" = 1 ;;
*) printf '%s\n' 'Unsupported RTL native stack selection' >&2; exit 1 ;;
esac
case "${SC_RTL_CALIBRATION:-0}" in
0) ;;
1) candidate=/work/rtl-api ;;
*) printf '%s\n' 'Unsupported RTL calibration source selection' >&2; exit 1 ;;
esac
python3 -I "$R/prepare.py" \
    --upstream /work/rtl-upstream/rtl8189ES_linux-81e7b8939cf2b4ba0a80da6786055ba0dc740362 \
    --patch /work/rtl-port/port.patch --tree "$candidate" --receipt "$A/rtl-source.json"
if test "${SC_RTL_CALIBRATION:-0}" = 1; then
    python3 -I "$R/test_calibration_prepare.py" > /work/rtl-calibration-tests.raw.txt 2>&1
    python3 -I "$C/tools/canonicalize-test-receipt.py" --input /work/rtl-calibration-tests.raw.txt \
        --output "$A/rtl-calibration-tests.txt" --policy "$A/rtl-calibration-test-policy.json"
    calibrated=/work/rtl-driver
    if test "${SC_RTL_STACK:-0}" = 1; then calibrated=/work/rtl-calibrated; fi
    python3 -I "$R/prepare-calibration.py" --source /work/rtl-api --tree "$calibrated" \
        --receipt "$A/rtl-calibration-source.json"
fi
if test "${SC_RTL_STACK:-0}" = 1; then
    native=/work/rtl-driver
    if test "${SC_RTL_PRODUCT:-0}" = 1; then native=/work/rtl-native; fi
    python3 -I "$R/prepare-stack.py" --source /work/rtl-calibrated --tree "$native" \
        --receipt "$A/rtl-native-stack-source.json"
    if test "${SC_RTL_PRODUCT:-0}" = 1; then
        python3 -I "$R/prepare-product.py" --source "$native" --tree /work/rtl-driver \
            --receipt "$A/rtl-product-source.json"
        python3 -I "$R/product/test_regulatory.py" --no-sanitize \
            --source /work/rtl-driver/os_dep/linux/wifi_regd.c --out "$A/rtl-regulatory-model.json"
    fi
    python3 -I "$R/native/test_lifecycle.py" --no-sanitize \
        --before /work/rtl-calibrated/os_dep/linux/os_intfs.c \
        --after /work/rtl-driver/os_dep/linux/os_intfs.c --out "$A/rtl-lifecycle-model.json"
    python3 -I "$R/native/test_identity.py" --no-sanitize \
        --source /work/rtl-driver/os_dep/linux/ioctl_cfg80211.c --out "$A/rtl-identity-model.json"
    python3 -I "$R/native/test_station.py" --no-sanitize \
        --source /work/rtl-driver/os_dep/linux/ioctl_cfg80211.c --out "$A/rtl-station-model.json"
fi
if ! make -C /work/source/linux O=/work/output M=/work/rtl-driver ARCH=arm64 \
    CONFIG_RTL8189ES=m -j"$SCBUILD_JOBS" modules > "$A/rtl-native-compile.log" 2>&1; then
    tail -60 "$A/rtl-native-compile.log"
    exit 1
fi
cp /work/rtl-driver/8189es.ko "$A/8189es.ko"
cp /work/output/.config "$A/kernel.config"
cp /work/output/Module.symvers "$A/Module.symvers"
python3 -I - "$K" "$A" "${SC_RTL_CALIBRATION:-0}" "${SC_RTL_STACK:-0}" "${SC_RTL_PRODUCT:-0}" <<'PY'
import hashlib,json,runpy,shutil,sys,tarfile
from pathlib import Path
k,a=map(Path,sys.argv[1:3]);calibrated=sys.argv[3]=='1';native_stack=sys.argv[4]=='1';product=sys.argv[5]=='1';c=k/'common';r=c/'wireless/rtl8189es';api=runpy.run_path(str(r/'prepare.py'));m=json.loads((k/'mt6990/cohorts/er701-source-1.json').read_text());ref=Path('/work/reference/cohort')
for name in ('kernel.config','Module.symvers'):
    if hashlib.sha256((a/name).read_bytes()).hexdigest()!=m['artifacts'][name]:
        raise ValueError('module Kbuild changed accepted native config/symvers')
up=Path('/work/rtl-upstream/rtl8189ES_linux-81e7b8939cf2b4ba0a80da6786055ba0dc740362');names=set(api['inventory'](up));lock=json.loads((r/'source.lock.json').read_text());expected=lock['ported-inventory-sha256']
if calibrated:
    lock=json.loads((r/'calibration.source.lock.json').read_text());names|=set(lock['files']);expected=lock['output-inventory-sha256']
if native_stack:
    lock=json.loads((r/'native.source.lock.json').read_text());names|=set(lock['files']);expected=lock['output-inventory-sha256']
if product:
    lock=json.loads((r/'product.source.lock.json').read_text());names|=set(lock['files']);expected=lock['output-inventory-sha256']
compiled=api['inventory'](Path('/work/rtl-driver'));selected={name:compiled.get(name) for name in names}
if api['SOURCE']['identity'](selected)!=expected:raise ValueError('module Kbuild changed pinned driver sources')
closure=Path('/work/module-closure');closure.mkdir()
with tarfile.open(ref/'modules.tar.gz') as t:t.extractall(closure,filter='data')
out=closure/'extra/8189es.ko'
if out.exists():raise ValueError('module closure would overwrite an existing provider')
out.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(a/'8189es.ko',out)
report=runpy.run_path(str(c/'tools/verify-cohort.py'))['verify'](a/'Module.symvers',closure,m['kernel-release'],config=a/'kernel.config')
if report['module_count']!=111:raise ValueError('complete native module dependency inventory differs')
(a/'rtl-complete-module-cohort.json').write_text(json.dumps(report,indent=2)+'\n')
log=(a/'rtl-native-compile.log').read_text();warnings=[line for line in log.splitlines() if 'warning:' in line]
receipt={'version':1,'scope':'Exact native CRC/source/compiler and complete provider-closure gate only; external module is not selected in base kernel features',
    'kernel-release':m['kernel-release'],'complete-provider-modules':111,'crc-imports':report['versioned_imports_matching'],
    'source-inventory-unchanged-through-compilation':True,'accepted-native-config-and-symvers-unchanged':True,
    'calibration-source-hooks':calibrated,'native-stack-source-hooks':native_stack,'native-regulatory-product-hooks':product,'warning-lines':warnings,'firmware-assembly-admitted':False,'hardware-qualified':False,'deployment-authorised':False}
(a/'rtl-compile-scope.json').write_text(json.dumps(receipt,indent=2)+'\n')
if warnings:raise ValueError('new driver diagnostics require explicit source review')
PY
printf '%s\n' 'RTL8189ES native source/CRC compiler gate with all 111 providers; no native feature/cohort firmware selection or hardware acceptance.' \
    'See source/model receipts for prepared native callbacks; complete selectable cohort and actual board/hardware qualification remain required.' > "$A/BUILD-STATUS.txt"
