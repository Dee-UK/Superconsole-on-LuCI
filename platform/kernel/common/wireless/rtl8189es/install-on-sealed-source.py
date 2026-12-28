#!/usr/bin/env python3
"""Compose the pinned RTL layer onto another independently sealed common source."""
import argparse
import copy
import json
from pathlib import Path
import runpy

BASE=Path(__file__).resolve().parent
INSTALL=runpy.run_path(str(BASE/'install-tree.py'))
SOURCE=INSTALL['SOURCE']


def install(tree,driver,seal,reference):
    if type(seal.get('source-entries')) is not int or seal['source-entries']<1:raise ValueError('invalid sealed source count')
    before=SOURCE['inventory'](tree)
    if (SOURCE['identity'](before)!=seal['source-inventory-sha256']
            or len(before)!=seal['source-entries']):
        raise ValueError('independently sealed common source differs')
    files=INSTALL['API']['inventory'](driver)
    if SOURCE['identity'](files)!=reference['driver-input-inventory-sha256']:
        raise ValueError('pinned complete RTL product source differs')
    expected=copy.deepcopy(before)
    for name,row in reference['parents'].items():
        if before.get(name,{}).get('sha256')!=row['before']:
            raise ValueError('source features conflict at RTL parent: '+name)
        expected[name]={**before[name],'sha256':row['after']}
    prefix=INSTALL['PREFIX']
    for name,row in files.items():
        dest=prefix+'/'+name
        if dest in before:raise ValueError('source features conflict at RTL destination')
        expected[dest]={'type':'file','sha256':row['sha256'],'mode':0o755 if row['executable'] else 0o644}
    expected[prefix+'/Kconfig']={'type':'file','mode':0o644,'sha256':reference['selection-kconfig-sha256']}
    layer=copy.deepcopy(reference)
    layer['linux-input-inventory-sha256']=SOURCE['identity'](before)
    layer['linux-output-inventory-sha256']=SOURCE['identity'](expected)
    layer['linux-output-entries']=len(expected)
    layer.pop('linux-with-native-eeprom-inventory-sha256',None)
    # Existing installer independently checks every parent anchor/postimage,
    # every driver file/mode, safe destination and the complete prospective seal
    # before its first write. Default installer and earlier locks stay unchanged.
    proof=INSTALL['install'](tree,driver,layer)
    return {'version':1,'source-seal':seal,'source-parent-conflicts':False,
        'prospective-source-identity-verified':True,'layer-lock':layer,'installation':proof,
        'full-kernel-link-qualified':False,'firmware-admitted':False,'hardware-qualified':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ['tree','driver','source-lock','receipt']:p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args()
    if a.receipt.exists():raise ValueError('preserve source composition receipt')
    result=install(a.tree,a.driver,json.loads(a.source_lock.read_text()),json.loads((BASE/'integration.lock.json').read_text()))
    a.receipt.write_text(json.dumps(result,indent=2)+'\n')
