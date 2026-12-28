#!/bin/bash
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/ppe
L=/work/source/linux
O=/work/output
A="$SCBUILD_ARTIFACTS"
bash /work/recipe/src/build-platform/recipes/kernel-ppe-resources-compile.sh
targets=(drivers/misc/mediatek/medmcu/rv33/medmcu_helper.o drivers/misc/mediatek/ccmni/ccmni.o drivers/misc/mediatek/eccci/hif/ccci_hif_dpmaif.o)
cp "$O/.config" "$A/owner-baseline.config"
make -C "$L" O="$O" -j"$SCBUILD_JOBS" "${targets[@]}" > "$A/owner-baseline-compile.log" 2>&1
python3 -I "$P/mdma/prepare-native-med.py" --soc "$SC_KERNEL_SOC" --tree "$L" --receipt "$A/med-owner-source.json"
"$L/scripts/config" --file "$O/.config" --enable MTK_TINYSYS_MEDMCU_RV33_SUPPORT --enable MTK_PPE_NATIVE_MED
make -C "$L" O="$O" olddefconfig > "$A/owner-configure.log" 2>&1
grep -qx CONFIG_MTK_PPE_NATIVE_MED=y "$O/.config"
grep -qx CONFIG_MTK_TINYSYS_MEDMCU_SUPPORT=y "$O/.config"
grep -qx CONFIG_MTK_TINYSYS_MEDMCU_RV33_SUPPORT=y "$O/.config"
! grep -qE '^CONFIG_(HW_NAT|NETFILTER_XT_TARGET_FLOWOFFLOAD)=[ym]$' "$O/.config"
make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/owner-prepare.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" "${targets[@]}" > "$A/owner-native-compile.log" 2>&1
cp "$O/drivers/misc/mediatek/medmcu/rv33/medmcu_helper.o" "$A/native-med-owner.o"
cp "$O/drivers/misc/mediatek/ccmni/ccmni.o" "$A/native-ccmni-owner.o"
cp "$O/drivers/misc/mediatek/eccci/hif/ccci_hif_dpmaif.o" "$A/native-dpmaif-owner.o"
cp "$O/.config" "$A/kernel.config"
readelf -sW "$A/native-med-owner.o" > "$A/med-symbols.txt"
readelf -sW "$A/native-ccmni-owner.o" > "$A/ccmni-symbols.txt"
readelf -rW "$A/native-dpmaif-owner.o" > "$A/dpmaif-relocations.txt"
python3 -I - "$A" "$P" <<'PY'
import difflib,json,runpy,sys
from pathlib import Path
a,p=map(Path,sys.argv[1:]);parse=runpy.run_path(str(p.parent/'tools/check-warnings.py'))['parse']
before,old=parse((a/'owner-baseline-compile.log').read_text());after,new=parse((a/'owner-native-compile.log').read_text());added=after-before
if added:raise ValueError('new/increased native owner diagnostics: '+repr([new[n] for n in added]))
for name in ('mtk_ppe_med_ready','mtk_ppe_med_status','mtk_ppe_med_consume','mtk_ppe_med_register_notifier','mtk_ppe_med_unregister_notifier'):
 if not any(line.split()[-1:]==[name] and ' GLOBAL ' in line and ' UND ' not in line for line in (a/'med-symbols.txt').read_text().splitlines()):raise ValueError('native MED owner symbol missing: '+name)
if not any(line.split()[-1:]==['mtk_ppe_ccmni_endpoint'] and ' GLOBAL ' in line and ' UND ' not in line for line in (a/'ccmni-symbols.txt').read_text().splitlines()):raise ValueError('native CCMNI owner symbol missing')
relocations=(a/'dpmaif-relocations.txt').read_text()
if 'mtk_ppe_med_consume' not in relocations or any(n in relocations for n in ('ccmni_recycle_med_hnat_info','ccmni_set_ppe_rx_info','ppe_hook_rx_modem')):raise ValueError('DPMAIF native/legacy consumer ownership differs')
(a/'owner-config.diff').write_text(''.join(difflib.unified_diff((a/'owner-baseline.config').read_text().splitlines(True),(a/'kernel.config').read_text().splitlines(True),fromfile='native-path-baseline',tofile='native-med-owner')))
(a/'med-owner-proof.json').write_text(json.dumps({'version':1,'contract':'native-med-host-owner-v1','native-med-ccmni-dpmaif-objects':True,'baseline-warning-count':sum(before.values()),'native-warning-count':sum(after.values()),'new-or-increased-warnings':[],'built-in-med-owner':True,'legacy-hnat-excluded':True,'dpmaif-native-consumer-relocation':True,'legacy-consumer-relocations':False,'active-provider':False,'full-kernel-link-qualified':False,'hardware-qualified':False},indent=2)+'\n')
PY
printf '%s\n' 'Native MED/CCMNI/DPMAIF owner objects only; actual host/PPE wiring and complete trial cohort remain required. No hardware operation.' >> "$A/BUILD-STATUS.txt"
