#!/usr/bin/env python3
"""Materialize the internal common flow engine after its exact dependencies."""
import argparse
import hashlib
import json
from pathlib import Path
BASE=Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()


def prepare(tree):
    lock=json.loads((BASE/'native-flow-source.lock.json').read_text())
    for name,value in lock['prepared-context'].items():
        path=tree/name
        if any(p.is_symlink() for p in (path,*path.parents)) or sha(path.read_bytes())!=value:
            raise ValueError('native flow-engine dependency differs: '+name)
    outputs={}
    for name,value in lock['owned'].items():
        path=tree/'drivers/net/mediatek-ppe'/name;raw=(BASE/name).read_bytes()
        if path.exists() or any(p.is_symlink() for p in (path,*path.parents)) or sha(raw)!=value:
            raise ValueError('flow-engine source/target differs: '+name)
        outputs[path]=raw
    for path,raw in outputs.items():path.write_bytes(raw)
    return {'version':1,'contract':lock['contract'],'resource-contract-version':3,'owned':lock['owned'],'prepared-context':lock['prepared-context'],'built-in-owner-only':True,'active-provider':False,'hardware-qualified':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--tree',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
    if a.receipt.exists():raise ValueError('flow-engine receipt exists')
    a.receipt.write_text(json.dumps(prepare(a.tree),indent=2)+'\n')
