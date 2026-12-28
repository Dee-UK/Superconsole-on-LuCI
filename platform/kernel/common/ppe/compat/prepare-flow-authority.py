#!/usr/bin/env python3
"""Restrict the optional native PPE Ethernet/WED adapters to nft flowtable setup."""
import argparse
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
PATHS = ('drivers/net/ethernet/mediatek/mtk_ppe_offload.c',
         'drivers/net/ethernet/mediatek/mtk_wed.c')
sha = lambda data: hashlib.sha256(data).hexdigest()


def transform(raw):
    old = b'\tcase TC_SETUP_BLOCK:\n\tcase TC_SETUP_FT:'
    if raw.count(old) != 1:
        raise ValueError('native PPE setup origin context differs')
    return raw.replace(old, b'\tcase TC_SETUP_FT:', 1)


def prepare(tree, soc):
    lock = json.loads((BASE/'flow-authority.lock.json').read_text())
    rows = lock['sources'][soc]; results = {}
    for name, row in rows.items():
        path = tree/name
        if any(p.is_symlink() for p in (path, *path.parents)):
            raise ValueError('flow authority source symlink')
        raw = path.read_bytes()
        if sha(raw) != row['before']:
            raise ValueError('flow authority preimage differs: '+name)
        if name in PATHS:
            result = transform(raw)
            if sha(result) != row['after']:
                raise ValueError('flow authority output differs: '+name)
            results[name] = result
    for name, data in results.items():
        (tree/name).write_bytes(data)
    return {'version': 1, 'soc': soc, 'files': rows,
            'origin': 'TC_SETUP_FT only; ordinary TC_SETUP_BLOCK is unsupported',
            'flow-commands': ['FLOW_CLS_REPLACE', 'FLOW_CLS_DESTROY', 'FLOW_CLS_STATS'],
            'selected-by-product-cohorts': False, 'provider-enabled': False,
            'hardware-qualified': False, 'deployment-authorised': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tree', type=Path, required=True)
    p.add_argument('--soc', choices=('mt6890', 'mt6990'), required=True)
    p.add_argument('--receipt', type=Path, required=True)
    a = p.parse_args()
    if a.receipt.exists():
        raise ValueError('flow authority receipt exists')
    a.receipt.write_text(json.dumps(prepare(a.tree, a.soc), indent=2)+'\n')
