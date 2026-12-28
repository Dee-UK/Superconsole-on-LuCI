#!/usr/bin/env python3
"""Materialize the reusable native TM1646 driver in a pinned kernel composition."""
import argparse
import hashlib
import json
from pathlib import Path
import re

BASE=Path(__file__).resolve().parent
sha=lambda raw:hashlib.sha256(raw).hexdigest()

def transform(name, raw):
    text=raw.decode()
    if name=='drivers/auxdisplay/Kconfig':
        anchor='\nendif # AUXDISPLAY'
        if text.count(anchor)!=1:raise ValueError('auxdisplay Kconfig context differs')
        text=text.replace(anchor,(BASE/'Kconfig').read_text()+anchor,1)
    elif name=='drivers/auxdisplay/Makefile':
        text+='\nobj-$(CONFIG_AUXDISPLAY_TM1646) += tm1646-gpio.o\n'
    elif name=='Documentation/devicetree/bindings/vendor-prefixes.yaml':
        matches=list(re.finditer(r'^  "\^([a-z0-9-]+),\.\*":\n',text,re.M))
        if not matches or any(m[1]=='titanmec' for m in matches):raise ValueError('vendor prefix context differs')
        following=next((m for m in matches if m[1]>'titanmec'),None)
        if following is None:raise ValueError('vendor prefix insertion context absent')
        block='  "^titanmec,.*":\n    description: Titan Micro Electronics\n'
        text=text[:following.start()]+block+text[following.start():]
    else:raise ValueError('unknown native display source')
    return text.encode()

def prepare(tree,soc):
    lock=json.loads((BASE/'source.lock.json').read_text());row=lock['sources'][soc];outputs={}
    for name,value in row['read-only'].items():
        path=tree/name
        if any(p.is_symlink() for p in (path,*path.parents)) or sha(path.read_bytes())!=value:
            raise ValueError('native display API differs: '+name)
    for name,value in row['files'].items():
        path=tree/name
        if any(p.is_symlink() for p in (path,*path.parents)):raise ValueError('native display source symlink')
        raw=path.read_bytes()
        if sha(raw)!=value['before']:raise ValueError('native display preimage differs: '+name)
        result=transform(name,raw)
        if sha(result)!=value['after']:raise ValueError('native display output differs: '+name)
        outputs[name]=result
    for dest,entry in lock['owned'].items():
        target=tree/dest
        if target.exists() or any(p.is_symlink() for p in (target,*target.parents)):
            raise ValueError('native display destination exists or traverses symlink')
        raw=(BASE/entry['source']).read_bytes()
        if sha(raw)!=entry['sha256']:raise ValueError('native display owned source differs')
        outputs[dest]=raw
    for name,raw in outputs.items():
        path=tree/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(raw)
    return {'version':1,'soc':soc,'files':row['files'],'read-only':row['read-only'],'owned':lock['owned'],
        'native-interfaces':['linedisp message/scroll/glyph map','LED class brightness 0..8'],
        'all-18-ram-addresses-initialized':True,'maximum-packet-data-bytes':16,
        'normal-updates-deferred-from-nonsleeping-callbacks':True,'teardown-blanking-in-sleepable-context':True,'gpio-numbers-in-driver':False,'board-binding-selected':False,
        'physical-controller-identity-qualified':False,'hardware-qualified':False,'deployment-authorised':False}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tree',required=True,type=Path);p.add_argument('--soc',required=True,choices=('mt6890','mt6990'))
    p.add_argument('--receipt',required=True,type=Path);a=p.parse_args()
    if a.receipt.exists():raise ValueError('native display receipt exists')
    a.receipt.write_text(json.dumps(prepare(a.tree,a.soc),indent=2)+'\n')
