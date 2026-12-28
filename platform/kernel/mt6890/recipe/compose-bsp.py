#!/usr/bin/env python3
"""Compose pinned MT6890 BSP inputs using the common source mechanism."""
import argparse
import json
from pathlib import Path
import runpy
BASE=Path(__file__).resolve().parent.parent
SHARED=BASE.parent/'common/source/compose.py'
_module=runpy.run_path(str(SHARED))
for _name in ('digest','identity','inventory','safe_file','components','compose'):
    globals()[_name]=_module[_name]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('tree','reference','receipt'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    if a.receipt.exists():raise ValueError('receipt already exists')
    raw=(BASE/'bsp-overlay.lock.json').read_bytes();lock=json.loads(raw)
    plan_raw=(BASE/'composition-plan.json').read_bytes()
    result=compose(a.tree,a.reference,lock,json.loads(plan_raw))
    result['composition_plan_sha256']=digest(plan_raw)
    result['common_recipe_sha256']=digest(SHARED.read_bytes())
    result.update(lock_sha256=digest(raw),recipe_sha256=digest(Path(__file__).read_bytes()),
                  scope='reference BSP composition before ordered reconciliation',hardware_qualified=False)
    a.receipt.write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':main()
