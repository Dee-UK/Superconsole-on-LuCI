#!/bin/bash
set -euo pipefail
# Preserve the immutable Alpha composition/compiler/bootstrap/DT pipeline.
# Only the named native PPE source/config feature and derived capability report
# change; this independent candidate cannot move a frozen Alpha dependency.
test "$(sha256sum /work/compiler/e5-kernel.sh | cut -d' ' -f1)" = 99f92dc62e8e03e2e164e26feb51822a9fd85ea91f2b9804e5dc2bf1fb7f8ab0
mv /work/compiler/e5-kernel.sh /work/compiler/e5-kernel-original.sh
cat > /work/compiler/e5-kernel.sh <<'WRAPPER'
#!/bin/bash
set -euo pipefail
P=/work/ppe/src/platform/kernel/common/ppe
C=/work/correction/src/platform/kernel/common/reserved-memory
L=/work/source/linux
A="$SCBUILD_ARTIFACTS"
python3 -I "$C/tests/check_sspm.py" --reference /work/reference/linux/drivers/misc/mediatek/sspm/v2 --no-sanitize > "$A/sspm-regression-tests.txt" 2>&1
python3 -I "$C/prepare-sspm.py" --tree "$L" --receipt "$A/sspm-source.json"
python3 -I "$P/compat/prepare-path-abi.py" --soc mt6890 --tree "$L" --baseline "$L/include/linux/sc_ppe_path_before.private.h" --receipt "$A/path-abi-source.json"
python3 -I "$P/ccmni/prepare-native-path.py" --soc mt6890 --tree "$L" --receipt "$A/native-path-source.json"
python3 -I "$P/core/prepare-resources.py" --soc mt6890 --tree "$L" --receipt "$A/resource-source.json"
python3 -I "$P/host/prepare-native-core.py" --soc mt6890 --tree "$L" --receipt "$A/native-core-source.json"
python3 -I "$P/mdma/prepare-native-med.py" --soc mt6890 --tree "$L" --receipt "$A/med-owner-source.json"
python3 -I "$P/host/prepare-native-eth.py" --soc mt6890 --tree "$L" --receipt "$A/eth-host-source.json"
cat /work/ppe/src/platform/kernel/common/config/native-ppe-trial.config >> "$SC_KERNEL_CONFIG_FRAGMENT"
bash /work/compiler/e5-kernel-original.sh
python3 -I - /work/output "$A" <<'PY'
import json,re,subprocess,sys
from pathlib import Path
out,a=map(Path,sys.argv[1:]);text=(out/'.config').read_text()
for name in ('MTK_PPE_MDMA','MTK_PPE_NATIVE_ETH','MTK_PPE_NATIVE_MED','MTK_PPE_RESOURCE_CORE','NF_CONNTRACK','NF_NAT','NF_TABLES','NF_FLOW_TABLE','NFT_FLOW_OFFLOAD'):
 if 'CONFIG_'+name+'=y\n' not in text:raise ValueError('native trial feature missing: '+name)
for name in ('HW_NAT','NETFILTER_XT_TARGET_FLOWOFFLOAD','NET_MEDIATEK_SOC_WED','MTK_WED_SUPPORT'):
 if any('CONFIG_'+name+'='+value+'\n' in text for value in ('y','m')):raise ValueError('competing owner selected: '+name)
symbols=(a/'System.map').read_text()
for name in ('mtk_ppe_native_eth_create','mtk_ppe_native_eth_stats','mtk_ppe_native_flow_replace','mtk_ppe_native_ft_setup','mtk_ppe_med_consume','mtk_ppe_ccmni_endpoint','sc_native_eth_setup_tc'):
 if not any(line.split()[-1:]==[name] for line in symbols.splitlines()):raise ValueError('native trial linked symbol missing: '+name)
order={}
for label,ending in [('network','net_dev_init4'),('resources','mtk_ppe_resources_init4s'),('ethernet','mtk_driver_init6')]:
 found=[(int(line.split()[0],16),line.split()[-1]) for line in symbols.splitlines() if line.split()[-1].startswith('__initcall') and line.split()[-1].endswith('_'+ending)]
 if len(found)!=1:raise ValueError('linked native initcall absent/ambiguous: '+label)
 order[label]={'address':hex(found[0][0]),'symbol':found[0][1]}
if not int(order['network']['address'],16)<int(order['resources']['address'],16)<int(order['ethernet']['address'],16):raise ValueError('linked network/resource/Ethernet startup order differs')
sections=subprocess.check_output(['readelf','-SW',str(out/'drivers/net/mediatek-ppe/mtk_ppe_resources.o')],text=True)
if '.initcall4s.init' not in sections:raise ValueError('native resource startup section differs')
(a/'resource-builtin-sections.txt').write_text(sections)
(a/'native-ppe-link-proof.json').write_text(json.dumps({'version':1,'native-provider-full-kernel-link':True,'source-variant':'composed-common-swconfig','host-stat-layout-version':1,'legacy-hnat-xt-wed-excluded':True,'resource-builtin-initcall':'4s','linked-initcall-order':order,'hardware-qualified':False,'deployment-authorised':False},indent=2)+'\n')
PY
WRAPPER
export SC_KERNEL_VARIANT=e5-250ma
export SC_KERNEL_SWITCHING_IMPL=swconfig-mt753x
bash /work/recipe/src/build-platform/recipes/mt6890-variant-kernel.sh
# The pinned base pipeline describes its original unselected PPE profile. This
# candidate has an explicit declarative overlay and a newly pinned catalogue.
mv "$SCBUILD_ARTIFACTS/features.json" /work/features-before-ppe-overlay.json
python3 -I /work/ppe/src/platform/kernel/common/tools/feature-manifest.py \
 --profile /work/ppe/src/platform/kernel/common/features/profiles/e5-250ma.json \
 --profile-overlay /work/ppe/src/platform/kernel/common/features/profiles/e5-ppe-trial.overlay.json \
 --config /work/output/.config --cohort "$SCBUILD_ARTIFACTS/module-cohort.json" \
 --output "$SCBUILD_ARTIFACTS/features.json"
printf '%s\n' 'Independent native PPE trial compiler candidate; Alpha.2 swconfig freeze unchanged. Reproduction, release assembly admission and separately approved hardware qualification remain required.' >> "$SCBUILD_ARTIFACTS/BUILD-STATUS.txt"
