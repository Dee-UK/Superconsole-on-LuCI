#!/usr/bin/env python3
"""Materialize the same owned native-rule parser against both pinned Linux APIs."""
import argparse
import hashlib
import json
from pathlib import Path
BASE=Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()


def prepare(tree,soc):
    lock=json.loads((BASE/'flow-rule-source.lock.json').read_text())
    for name,value in lock['native'][soc]['files'].items():
        path=tree/name
        if any(p.is_symlink() for p in (path,*path.parents)) or sha(path.read_bytes())!=value:
            raise ValueError('native rule API source differs: '+name)
    outputs={}
    for name,value in lock['owned'].items():
        path=tree/'drivers/net/mediatek-ppe'/name;raw=(BASE/name).read_bytes()
        if any(p.is_symlink() for p in (path,*path.parents)) or path.exists() or sha(raw)!=value:
            raise ValueError('native rule parser source/target differs: '+name)
        if not path.parent.is_dir():raise ValueError('resource core must be prepared first')
        outputs[path]=raw
    for path,raw in outputs.items():path.write_bytes(raw)
    return {'version':1,'contract':lock['contract'],'soc':soc,'native-api':lock['native'][soc],'owned':lock['owned'],'active-provider':False,'hardware-qualified':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--tree',type=Path,required=True);p.add_argument('--soc',choices=('mt6890','mt6990'),required=True);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
    if a.receipt.exists():raise ValueError('native rule receipt exists')
    a.receipt.write_text(json.dumps(prepare(a.tree,a.soc),indent=2)+'\n')
