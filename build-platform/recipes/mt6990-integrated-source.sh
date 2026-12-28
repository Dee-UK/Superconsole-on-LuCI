#!/bin/bash
set -euo pipefail
K=/work/recipe/src/platform/kernel
C="$K/common"
R="$C/wireless/rtl8189es"
L=/work/source/linux
A="$SCBUILD_ARTIFACTS"
O=/work/output
mkdir -p "$O" "$A"
python3 -I "$R/prepare.py" --upstream /work/rtl-upstream/rtl8189ES_linux-81e7b8939cf2b4ba0a80da6786055ba0dc740362 \
    --patch /work/rtl-port/port.patch --tree /work/rtl-api --receipt "$A/rtl-source.json"
python3 -I "$R/prepare-calibration.py" --source /work/rtl-api --tree /work/rtl-calibrated --receipt "$A/rtl-calibration-source.json"
python3 -I "$R/prepare-stack.py" --source /work/rtl-calibrated --tree /work/rtl-native --receipt "$A/rtl-native-stack-source.json"
python3 -I "$R/prepare-product.py" --source /work/rtl-native --tree /work/rtl-product --receipt "$A/rtl-product-source.json"
python3 -I "$R/install-on-sealed-source.py" --tree "$L" --driver /work/rtl-product \
    --source-lock "$K/mt6990/native-ppe-source.lock.json" --receipt "$A/rtl-composite-source.json"
python3 -I "$C/storage/mediatek/prepare-mt6990.py" --tree "$L" --receipt "$A/mmc-source.json"
python3 -I "$C/wireless/prepare-eeprom.py" --soc mt6990 --tree "$L" --receipt "$A/wireless-calibration-source.json"
python3 -I - "$C" "$L" "$A" <<'PY'
from pathlib import Path
import json,runpy,sys
c,l,a=map(Path,sys.argv[1:]);api=runpy.run_path(str(c/'source/compose.py'));entries=api['inventory'](l)
rtl=json.loads((a/'rtl-composite-source.json').read_text());mmc=json.loads((a/'mmc-source.json').read_text());wireless=json.loads((a/'wireless-calibration-source.json').read_text())
# Reverse only the two declared subsequent stages back to the independently
# admitted RTL/native-PPE union. A resealed extra file or mutation cannot pass.
prior=dict(entries)
for name,row in wireless['files'].items():
 if prior.get(name,{}).get('sha256')!=row['after']:raise ValueError('EEPROM stage postimage differs')
 prior[name]={**prior[name],'sha256':row['before']}
for name,row in [(mmc['source'],mmc),(mmc['binding']['source'],mmc['binding'])]:
 if prior.get(name,{}).get('sha256')!=row['after']:raise ValueError('MMC stage postimage differs')
 prior[name]={**prior[name],'sha256':row['before']}
if api['identity'](prior)!=rtl['installation']['linux-output-inventory-sha256']:raise ValueError('undeclared source mutation outside composed stages')
(a/'integrated-source-inventory.json').write_text(json.dumps(entries,sort_keys=True,indent=2)+'\n')
(a/'integrated-source.json').write_text(json.dumps({'version':1,'source-input':'mt6990-native-ppe-source-v1',
 'input-source-inventory-sha256':rtl['source-seal']['source-inventory-sha256'],
 'source-inventory-sha256':api['identity'](entries),'source-entries':len(entries),
 'stages':['Sealed common native PPE','Pinned RTL API/calibration/lifecycle/identity/telemetry/regulatory product layer','Native MMC regulator/pwrseq and shared TOP/VCORE resources','Shared native mt76 EEPROM loader'],
 'all-stage-pre-postimages-and-source-inventories-checked':True,'undeclared-source-changes':False,
 'full-kernel-link-qualified':False,'board-binding-qualified':False,'firmware-admitted':False,'hardware-qualified':False},indent=2)+'\n')
PY
python3 -I "$C/tools/prepare-empty-initramfs.py" --output /work/product-bootstrap.cpio --receipt "$A/bootstrap.json"
python3 -I "$C/tools/merge-config-policy.py" --output /work/integrated-policy.config --allow-override CONFIG_LOCALVERSION \
    "$K/mt6990/config/common-crc.config" "$C/config/native-ppe-trial.config" "$C/config/wireless-rtl8189es.config" "$K/mt6990/config/integrated-candidate.config"
cp /work/config/kernel.config "$O/.config"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' SOURCE_DATE_EPOCH=0
export PAHOLE=/nonexistent/pahole
unset CROSS_COMPILE CC CXX LD AS HOSTCC HOSTCXX
test "$(gcc -dumpfullversion)" = 15.2.0
(cd "$O"; "$L/scripts/kconfig/merge_config.sh" -m -O "$O" "$O/.config" /work/integrated-policy.config) > "$A/configure.log" 2>&1
make -C "$L" O="$O" olddefconfig >> "$A/configure.log" 2>&1
cp "$O/.config" "$A/kernel.config"
cp /work/integrated-policy.config "$A/integrated-policy.config"
make -s -C "$L" O="$O" kernelrelease > "$A/kernel.release"
python3 -I - "$C" "$A" <<'PY'
import json,runpy,sys
from pathlib import Path
c,a=map(Path,sys.argv[1:]);api=runpy.run_path(str(c/'source/compose.py'))
if api['identity'](api['inventory'](Path('/work/source/linux')))!=json.loads((a/'integrated-source.json').read_text())['source-inventory-sha256']:raise ValueError('source changed during config preparation')
cfg=runpy.run_path(str(c/'tools/verify-config-transition.py'))['settings']
before=cfg(Path('/work/config/kernel.config').read_bytes());after=cfg((a/'kernel.config').read_bytes());policy=cfg((a/'integrated-policy.config').read_bytes())
for k,v in policy.items():
 if after.get(k,'n')!=v:raise ValueError('explicit integrated request refused: '+k)
if (a/'kernel.release').read_text().strip()!='6.18.44-sc-mt6990.5':raise ValueError('integrated software release differs')
changes={k:{'before':before.get(k,'n'),'after':after.get(k,'n'),'classification':'explicit' if k in policy else 'derived-review-required'} for k in sorted(before.keys()|after.keys()) if before.get(k,'n')!=after.get(k,'n')}
(a/'integrated-config-inspection.json').write_text(json.dumps({'version':1,'changes':changes,'all-explicit-requests-met':True,
 'derived-changes-review-required':True,'full-kernel-link-qualified':False,'firmware-admitted':False,'hardware-qualified':False},indent=2)+'\n')
PY
tar -C /work/source --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner -cf - linux | zstd -T1 -8 -o "$A/mt6990-integrated-source.tar.zst"
printf '%s\n' 'Sealed native PPE + RTL8189ES calibration/native stack + native MMC source/config inspection only. No full compiler, board, firmware or hardware admission. Existing cohorts unchanged.' > "$A/BUILD-STATUS.txt"
