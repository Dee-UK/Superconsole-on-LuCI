#!/usr/bin/env python3
"""Check native PPE configuration, linked symbols and existing initcall order."""
import json,re,subprocess,sys
from pathlib import Path
import argparse
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output',type=Path,required=True);parser.add_argument('--artifacts',type=Path,required=True)
args=parser.parse_args();out,a=args.output,args.artifacts;text=(out/'.config').read_text()
for name in ('MTK_PPE_MDMA','MTK_PPE_NATIVE_ETH','MTK_PPE_NATIVE_MED','MTK_PPE_RESOURCE_CORE','NF_CONNTRACK','NF_NAT','NF_TABLES','NF_FLOW_TABLE','NFT_FLOW_OFFLOAD'):
 if 'CONFIG_'+name+'=y\n' not in text:raise ValueError('native trial feature missing: '+name)
for name in ('HW_NAT','NETFILTER_XT_TARGET_FLOWOFFLOAD','NET_MEDIATEK_SOC_WED','MTK_WED_SUPPORT'):
 if any('CONFIG_'+name+'='+value+'\n' in text for value in ('y','m')):raise ValueError('competing owner selected: '+name)
symbols=(a/'System.map').read_text()
software_rx='CONFIG_MTK_PPE_NATIVE_SOFTWARE_RX=y\n' in text
if software_rx:
 for name in ('mtk_ppe_native_eth_pause','mtk_ppe_native_eth_resume','mtk_ppe_native_flow_prepare_software','mtk_ppe_native_ft_prepare_software','mtk_ppe_native_hw_prepare_software'):
  if not any(line.split()[-1:]==[name] for line in symbols.splitlines()):raise ValueError('baseline software receive linked symbol missing: '+name)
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
(a/'native-ppe-link-proof.json').write_text(json.dumps({'version':2,'native-provider-full-kernel-link':True,'baseline-software-rx-selected':software_rx,'source-variant':json.loads((a/'eth-host-source.json').read_text())['source-variant'],'host-stat-layout-version':1,'legacy-hnat-xt-wed-excluded':True,'resource-builtin-initcall':'4s','linked-initcall-order':order,'hardware-qualified':False,'deployment-authorised':False},indent=2)+'\n')
