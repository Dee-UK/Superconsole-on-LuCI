#!/bin/bash
set -euo pipefail
K=/work/recipe/src/platform/kernel
C="$K/common"
A="$SCBUILD_ARTIFACTS"
export SC_KERNEL_BASE_CONFIG=/work/config/kernel.config
export SC_KERNEL_NATIVE_PPE=1 SC_KERNEL_WIRELESS_FAMILY=none
if ! bash /work/recipe/src/build-platform/recipes/mt6990-common-kernel.sh > "$A/native-compile.log" 2>&1; then
    tail -60 "$A/native-compile.log"
    exit 1
fi
python3 -I - "$C" "$A" <<'PY'
import json,re,runpy,subprocess,sys
from pathlib import Path
c,a=map(Path,sys.argv[1:]);l=Path('/work/source/linux');out=Path('/work/output');text=(a/'kernel.config').read_text()
for name in ['MTK_PPE_MDMA','MTK_PPE_NATIVE_ETH','MTK_PPE_NATIVE_MED','MTK_PPE_RESOURCE_CORE','NF_CONNTRACK','NF_NAT','NF_TABLES','NF_FLOW_TABLE','NFT_FLOW_OFFLOAD']:
 if 'CONFIG_'+name+'=y\n' not in text:raise ValueError('native trial feature absent: '+name)
if re.search(r'^CONFIG_(HW_NAT|NETFILTER_XT_TARGET_FLOWOFFLOAD|NET_MEDIATEK_SOC_WED|MTK_WED_SUPPORT)=[ym]$',text,re.M):raise ValueError('competing legacy/extended owner selected')
api=runpy.run_path(str(c/'source/compose.py'));source=api['identity'](api['inventory'](l));proof=json.loads((a/'native-ppe-source-before-compile.json').read_text())
if source!=proof['complete-prepared-inventory-sha256']:raise ValueError('native PPE source changed during compilation')
log=(a/'native-compile.log').read_text()
if re.search(r'warning:|error:|WARNING:|undefined reference',log):raise ValueError('native PPE compiler/link diagnostics require review')
symbols=(a/'System.map').read_text()
for name in ['mtk_ppe_native_eth_create','mtk_ppe_native_eth_stats','mtk_ppe_native_flow_replace','mtk_ppe_native_ft_setup','mtk_ppe_med_consume','mtk_ppe_ccmni_endpoint','sc_native_eth_setup_tc']:
 if not any(line.split()[-1:]==[name] for line in symbols.splitlines()):raise ValueError('native PPE linked provider absent: '+name)
for name in ['hnat_init','hnat_probe']:
 if any(line.split()[-1:]==[name] for line in symbols.splitlines()):raise ValueError('legacy HNAT provider remains linked')
order={}
for label,ending in [('network','net_dev_init4'),('resources','mtk_ppe_resources_init4s'),('ethernet','mtk_driver_init6')]:
 found=[(int(line.split()[0],16),line.split()[-1]) for line in symbols.splitlines() if line.split()[-1].startswith('__initcall') and line.split()[-1].endswith('_'+ending)]
 if len(found)!=1:raise ValueError('native startup entry absent/ambiguous: '+label)
 order[label]={'address':hex(found[0][0]),'symbol':found[0][1]}
if not int(order['network']['address'],16)<int(order['resources']['address'],16)<int(order['ethernet']['address'],16):raise ValueError('native startup order differs')
sections=subprocess.check_output(['readelf','-SW',str(out/'drivers/net/mediatek-ppe/mtk_ppe_resources.o')],text=True)
if '.initcall4s.init' not in sections:raise ValueError('native resource startup section differs')
(a/'resource-builtin-sections.txt').write_text(sections)
feature=json.loads((a/'features.json').read_text())['features']['native-ppe']
if feature['selection']!='selected' or not feature['configuration-requirements-met']:raise ValueError('native feature declaration differs')
(a/'native-ppe-link-proof.json').write_text(json.dumps({'version':1,'soc':'mt6990','scope':'Initial IPv4 TCP Ethernet/cellular native PPE full compiler/link only; no board/firmware/hardware admission',
 'native-provider-full-kernel-link':True,'source-inventory-sha256':source,'native-source-unchanged':True,'legacy-hnat-xt-wed-excluded':True,
 'host-stat-layout-version':1,'resource-builtin-initcall':'4s','linked-initcall-order':order,'compiler-warning-count':0,
 'hardware-qualified':False,'deployment-authorised':False},indent=2)+'\n')
PY
printf '%s\n' 'Independent common MT6990 native PPE initial IPv4 TCP compiler candidate; original MT6990 and all E5 frozen cohorts unchanged.' \
    'No DT, firmware/root/recovery or hardware admission; complete module/reproduction and later owner-approved trials remain required.' >> "$A/BUILD-STATUS.txt"
