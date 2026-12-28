#!/usr/bin/env python3
"""Verify a complete prepared SoC tree and the exact shared EEPROM stage read-only."""
import argparse
import json
from pathlib import Path
import re
import runpy

BASE=Path(__file__).resolve().parent
SOURCE=runpy.run_path(str(BASE.parent/'source/compose.py'))


def verify(tree,wireless,lock,wireless_lock):
    if type(lock.get('schema'))is not int or lock['schema']!=1 or lock.get('soc') not in wireless_lock['sources']:
        raise ValueError('prepared source lock identity differs')
    if type(lock.get('source-entries'))is not int or lock['source-entries']<=0 or any(
            not re.fullmatch('[0-9a-f]{64}',lock.get(k,'')) for k in ['source-inventory-sha256','compiler-inventory-sha256']):
        raise ValueError('prepared source seal differs')
    expected={'version':1,'soc':lock['soc'],'property':'mediatek,eeprom-firmware',
        'files':wireless_lock['sources'][lock['soc']],'legacy-source-selection-unchanged':True,
        'default-eeprom-minimum-size-checked':True,'hardware-qualified':False,'deployment-authorised':False}
    if wireless!=expected:raise ValueError('native EEPROM preparation receipt differs')
    actual=SOURCE['inventory'](tree)
    if len(actual)!=lock['source-entries'] or SOURCE['identity'](actual)!=lock['compiler-inventory-sha256']:
        raise ValueError('complete prepared compiler source differs')
    before=dict(actual)
    for name,row in expected['files'].items():
        if actual.get(name,{}).get('type')!='file' or actual[name]['sha256']!=row['after']:
            raise ValueError('native EEPROM postimage differs: '+name)
        before[name]={**actual[name],'sha256':row['before']}
    if SOURCE['identity'](before)!=lock['source-inventory-sha256']:
        raise ValueError('source changed outside the declared native EEPROM stage')
    return {'version':1,'scope':'Complete prepared SoC source plus exact shared native EEPROM stage',
        'soc':lock['soc'],'source-inventory-sha256':lock['source-inventory-sha256'],
        'complete-prepared-inventory-sha256':SOURCE['identity'](actual),'source-entries':len(actual),
        'shared-eeprom-files':expected['files'],'undeclared-source-changes':False,'hardware-qualified':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ['tree','wireless-receipt','lock','receipt']:p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args()
    if a.receipt.exists():raise ValueError('prepared-source receipt exists')
    result=verify(a.tree,json.loads(a.wireless_receipt.read_text()),json.loads(a.lock.read_text()),json.loads((BASE/'source.lock.json').read_text()))
    a.receipt.write_text(json.dumps(result,indent=2)+'\n')
