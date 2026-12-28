#!/bin/bash
set -euo pipefail
# Reuse the maintained common composition; SSPM is already reconciled there.
R=/work/recipe/src/platform/kernel
export SC_KERNEL_BOOT_CONTROL_NANDX=1
export SC_KERNEL_CELLULAR_SOFTWARE_FALLBACK=1
export SC_KERNEL_VARIANT=e5-250ma
export SC_KERNEL_FEATURE_PROFILE="${SC_KERNEL_FEATURE_PROFILE:-$R/common/features/profiles/e5-boot-success-candidate.json}"
export SC_KERNEL_BOARD_POST_CONTRACT="${SC_KERNEL_BOARD_POST_CONTRACT:-$R/mt6890/dts/e5-boot-success-board.contract.json}"
bash /work/recipe/src/build-platform/recipes/mt6890-variant-kernel.sh
A="$SCBUILD_ARTIFACTS"
grep -qx CONFIG_SC_LK_AB0_BOOT_CONTROL=y "$A/kernel.config"
grep -qx CONFIG_SC_LK_AB0_NANDX=y "$A/kernel.config"
nm /work/output/vmlinux | grep ' T nandx_ab0_begin$' > "$A/boot-success-symbols.txt"
python3 -I "$R/common/boot-control/nandx/check-binding.py" --no-sanitize --out "$A/boot-success-binding-model.json"
python3 -I "$R/common/boot-control/check-lifetime.py" --no-sanitize --out "$A/boot-success-lifetime-model.json"
python3 -I - "$A" <<'PY'
import json,sys
from pathlib import Path
a=Path(sys.argv[1]);f=json.loads((a/'features.json').read_text())['features']['boot-success']
if f['state']!='built-in' or not f['configuration-requirements-met'] or f['required-modules'] or f['firmware']:
    raise ValueError('native built-in boot-success feature contract differs')
(a/'boot-success-qualification.json').write_text(json.dumps({
 'version':1,'scope':'Independent complete kernel and board software candidate only',
 'full-kernel-linked':True,'selected-feature':'boot-success','logical-NVMEM-contract-version':1,
 'ordinary-MTD-flags-and-rootfs-A-arm-preserved':True,
 'selected-DTB':'kernel-native-board.dtb','selected-DT-table':'kernel-native-board.dtimg',
 'firmware-assembly-admitted':False,'physical-media-recovery-qualified':False,
 'hardware-accessed':False,'deployment-authorised':False,
 'frozen-cohorts-changed':False},indent=2)+'\n')
PY
