#!/bin/bash
set -euo pipefail
K=/work/recipe/src/platform/kernel
C="$K/common"
R="$C/wireless/rtl8189es"
A="$SCBUILD_ARTIFACTS"
python3 -I "$R/prepare.py" \
    --upstream /work/rtl-upstream/rtl8189ES_linux-81e7b8939cf2b4ba0a80da6786055ba0dc740362 \
    --patch /work/rtl-port/port.patch --tree /work/rtl-api --receipt "$A/rtl-source.json"
python3 -I "$R/prepare-calibration.py" --source /work/rtl-api --tree /work/rtl-calibrated \
    --receipt "$A/rtl-calibration-source.json"
python3 -I "$R/prepare-stack.py" --source /work/rtl-calibrated --tree /work/rtl-native \
    --receipt "$A/rtl-native-stack-source.json"
python3 -I "$R/prepare-product.py" --source /work/rtl-native --tree /work/rtl-product \
    --receipt "$A/rtl-product-source.json"
python3 -I "$R/install-tree.py" --tree /work/source/linux --driver /work/rtl-product \
    --receipt "$A/rtl-linux-source.json"
D=/work/source/linux/drivers/net/wireless/realtek/rtl8189es
python3 -I "$R/product/test_regulatory.py" --no-sanitize --source "$D/os_dep/linux/wifi_regd.c" \
    --out "$A/rtl-regulatory-model.json"
python3 -I "$R/native/test_lifecycle.py" --no-sanitize --before /work/rtl-calibrated/os_dep/linux/os_intfs.c \
    --after "$D/os_dep/linux/os_intfs.c" --out "$A/rtl-lifecycle-model.json"
python3 -I "$R/native/test_identity.py" --no-sanitize --source "$D/os_dep/linux/ioctl_cfg80211.c" \
    --out "$A/rtl-identity-model.json"
python3 -I "$R/native/test_station.py" --no-sanitize --source "$D/os_dep/linux/ioctl_cfg80211.c" \
    --out "$A/rtl-station-model.json"
export SC_KERNEL_WIRELESS_FAMILY=rtl8189es
if ! bash /work/recipe/src/build-platform/recipes/mt6990-common-kernel.sh > "$A/native-compile.log" 2>&1; then
    tail -60 "$A/native-compile.log"
    exit 1
fi
python3 -I - "$C" "$A" <<'PY'
import json,runpy,sys
from pathlib import Path
c,a=map(Path,sys.argv[1:]);source=runpy.run_path(str(c/'source/compose.py'));proof=json.loads((a/'rtl-complete-source-before-compile.json').read_text())
actual=source['identity'](source['inventory'](Path('/work/source/linux')))
if actual!=proof['complete-prepared-inventory-sha256']:raise ValueError('integrated source changed during compilation')
log=(a/'native-compile.log').read_text()
if 'warning:' in log or 'error:' in log:raise ValueError('native compiler diagnostics require source review')
cohort=json.loads((a/'module-cohort.json').read_text());features=json.loads((a/'features.json').read_text());rtl=features['features']['wireless-rtl8189es']
if cohort['module_count']!=111 or len([m for m in cohort['modules'] if m['name']=='8189es'])!=1:raise ValueError('complete native provider inventory differs')
if rtl['selection']!='selected' or rtl['state'] not in ('modular','built-in-and-modular'):raise ValueError('native feature selection differs')
if '8189es' not in {row['name'] for row in rtl['required-modules']}:raise ValueError('native feature hides driver module')
(a/'rtl-integrated-qualification.json').write_text(json.dumps({'version':1,'complete-source-unchanged':True,
    'source-inventory-sha256':actual,'module-count':cohort['module_count'],'crc-imports':cohort['versioned_imports_matching'],
    'compiler-warning-count':0,'native-feature-selected':True,'firmware-assembly-admitted':False,'hardware-qualified':False},indent=2)+'\n')
PY
