#!/usr/bin/env python3
"""Materialize the same owned resource core in both pinned kernel compositions."""
import argparse
import hashlib
import json
from pathlib import Path
BASE=Path(__file__).resolve().parent
sha=lambda raw:hashlib.sha256(raw).hexdigest()
def prepare(tree,soc):
    lock=json.loads((BASE/'source.lock.json').read_text());outputs={};changes=[]
    for name,row in lock['sources'][soc].items():
        p=tree/name
        if any(t.is_symlink() for t in (p,*p.parents)):raise ValueError('resource context symlink: '+name)
        raw=p.read_bytes()
        if sha(raw)!=row['before']:raise ValueError('resource context differs: '+name)
        if name.endswith('/Kconfig'):new=raw+b'\nsource "drivers/net/mediatek-ppe/Kconfig"\n'
        else:new=raw+b'\nobj-$(CONFIG_MTK_PPE_RESOURCE_CORE) += mediatek-ppe/\n'
        if sha(new)!=row['after']:raise ValueError('resource transformation differs')
        outputs[name]=new;changes.append({'path':name,'before':sha(raw),'after':sha(new)})
    for name,row in lock['owned'].items():
        p=tree/name;raw=(BASE/row['source']).read_bytes()
        if p.exists() or p.is_symlink() or any(t.is_symlink() for t in p.parents):raise ValueError('resource output already exists: '+name)
        if sha(raw)!=row['sha256']:raise ValueError('owned resource source differs: '+name)
        outputs[name]=raw;changes.append({'path':name,'before':None,'after':sha(raw)})
    for name,raw in outputs.items():
        p=tree/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    return {'version':1,'soc':soc,'changes':changes,'same-common-core':True,'active-provider':False,'mmio-or-dma-access':False,'product-cohort-changed':False}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--soc',choices=('mt6890','mt6990'),required=True);p.add_argument('--tree',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args();a.receipt.write_text(json.dumps(prepare(a.tree,a.soc),indent=2)+'\n')
