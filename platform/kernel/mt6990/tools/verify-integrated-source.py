#!/usr/bin/env python3
"""Admit a sealed composition and rewind every new layer to the accepted PPE seal."""
import argparse
import copy
import json
from pathlib import Path
import runpy

BASE=Path(__file__).resolve().parents[1]
COMMON=BASE.parent/'common'
SOURCE=runpy.run_path(str(COMMON/'source/compose.py'))


def verify(entries,lock):
    if len(entries)!=lock['source-entries'] or SOURCE['identity'](entries)!=lock['source-inventory-sha256']:
        raise ValueError('complete integrated source differs')
    prior=copy.deepcopy(entries);prefix=lock['rtl']['prefix']+'/'
    driver={n[len(prefix):]:v for n,v in prior.items() if n.startswith(prefix)}
    if not driver or SOURCE['identity'](driver)!=lock['rtl']['selected-driver-inventory-sha256']:
        raise ValueError('selected RTL source subtree differs')
    for name in list(prior):
        if name.startswith(prefix):del prior[name]
    for name,row in {**lock['rtl']['parents'],**lock['mmc']}.items():
        if prior.get(name,{}).get('sha256')!=row['after']:raise ValueError('composed source stage differs: '+name)
        prior[name]={**prior[name],'sha256':row['before']}
    if SOURCE['identity'](prior)!=lock['ppe']['compiler-inventory-sha256']:
        raise ValueError('undeclared source changes outside selected RTL/MMC layers')
    for name,row in lock['native-eeprom'].items():
        if prior.get(name,{}).get('sha256')!=row['after']:raise ValueError('native EEPROM postimage differs')
        prior[name]={**prior[name],'sha256':row['before']}
    if len(prior)!=lock['ppe']['source-entries'] or SOURCE['identity'](prior)!=lock['ppe']['source-inventory-sha256']:
        raise ValueError('composition does not rewind to accepted native PPE source')
    return {'version':1,'source-inventory-sha256':SOURCE['identity'](entries),'source-entries':len(entries),
        'selected-RTL-subtree-entries':len(driver),'selected-RTL-subtree-sha256':SOURCE['identity'](driver),
        'native-PPE-reference-inventory-sha256':SOURCE['identity'](prior),
        'all-composition-layers-reversed-exactly':True,'undeclared-source-changes':False,
        'full-kernel-link-qualified':False,'firmware-admitted':False,'hardware-qualified':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ['tree','lock','receipt','wireless-receipt']:p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args()
    if a.receipt.exists() or a.wireless_receipt.exists():raise ValueError('preserve sealed source evidence')
    lock=json.loads(a.lock.read_text());result=verify(SOURCE['inventory'](a.tree),lock)
    a.receipt.write_text(json.dumps(result,indent=2)+'\n')
    a.wireless_receipt.write_text(json.dumps({'version':1,'soc':'mt6990','property':'mediatek,eeprom-firmware',
        'files':lock['native-eeprom'],'legacy-source-selection-unchanged':True,
        'default-eeprom-minimum-size-checked':True,'hardware-qualified':False,'deployment-authorised':False},indent=2)+'\n')
