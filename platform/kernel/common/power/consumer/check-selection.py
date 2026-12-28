#!/usr/bin/env python3
"""Admit only the explicitly declared native lifetime consumers; never switch power."""
import argparse
import hashlib
import json
import re
from pathlib import Path
import runpy

BASE=Path(__file__).resolve().parents[2]
POWER=runpy.run_path(str(BASE/'tools/check-power-domains.py'))
OF=runpy.run_path(str(BASE/'tools/check-native-of-match.py'))
sha=lambda raw:hashlib.sha256(raw).hexdigest()


def verify(tree,header,contract,domain_contract):
    if (set(contract)!={'version','driver-compatibles','selected-nodes','disabled-nodes','native-parent-buses'}
            or type(contract['version']) is not int or contract['version']!=1):
        raise ValueError('invalid native domain retention selection')
    names=contract['driver-compatibles']
    selected=contract['selected-nodes'];disabled=contract['disabled-nodes']
    if (not isinstance(names,list) or not names or any(not isinstance(n,str) or not re.fullmatch(r'[a-z0-9_,.-]+',n) for n in names)
            or len(set(names))!=len(names) or not selected or len(set(selected))!=len(selected)
            or len(set(disabled))!=len(disabled) or set(selected)&set(disabled)):
        raise ValueError('ambiguous domain retention declarations')
    if not isinstance(contract['native-parent-buses'],dict) or not contract['native-parent-buses']:
        raise ValueError('native parent population proof required')
    declared=set(selected)|set(disabled);seen=set();active=set()
    for node,values in tree.items():
        matches={v.lower() for v in values.get('compatible',b'').split(b'\0')}&{n.encode() for n in names}
        if not matches:continue
        seen.add(node)
        if POWER['available'](tree,node):active.add(node)
    if seen!=declared or active!=set(selected):
        raise ValueError('unexpected/missing/enabled native lifetime consumer')
    for node in disabled:
        if tree[node].get('status')!=b'disabled\0':raise ValueError('unselected inherited consumer not explicitly disabled')
    for node,name in contract['native-parent-buses'].items():
        if name.encode() not in tree.get(node,{}).get('compatible',b'').split(b'\0') or not POWER['available'](tree,node):
            raise ValueError('native parent bus population requirement absent')
        if any(not n.startswith(node+'/') for n in selected):raise ValueError('selected consumer outside declared native parent')
    links=POWER['verify'](tree,header,domain_contract)
    if not set(selected).issubset({r['node'] for r in links}):
        raise ValueError('selected consumer lacks exact native domain link proof')
    return {'version':1,'selected-native-consumers':selected,'disabled-inherited-consumers':disabled,
        'checked-domain-links':links,'native-runtime-reference-required':True,
        'runtime-binding-proven':False,'system-suspend-qualified':False,'hardware-qualified':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ['dtb','header','contract','domain-contract','vmlinux','out']:p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args()
    if a.out.exists():raise ValueError('preserve native retention evidence')
    raw=a.dtb.read_bytes();contract=json.loads(a.contract.read_text());elf=a.vmlinux.read_bytes()
    result=verify(OF['properties'](raw),a.header.read_bytes(),contract,json.loads(a.domain_contract.read_text()))
    data,headers,address=OF['symbol_bytes'](elf,'mtk_genpd_consumer_of_ids')
    resolved,_=OF['relocated_table'](elf,data,headers,address)
    if sorted(OF['compatibilities'](resolved,headers,False))!=sorted(contract['driver-compatibles']):
        raise ValueError('declared and actual native driver compatible set differs')
    result['native-driver-binding']=OF['verify'](elf,OF['properties'](raw),'mtk_genpd_consumer_of_ids',contract['selected-nodes'],False)
    result.update({'dtb-sha256':sha(raw),'contract-sha256':sha(a.contract.read_bytes()),
        'domain-contract-sha256':sha(a.domain_contract.read_bytes()),'native-header-sha256':sha(a.header.read_bytes())})
    a.out.write_text(json.dumps(result,indent=2)+'\n')
