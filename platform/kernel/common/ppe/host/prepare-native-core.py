#!/usr/bin/env python3
"""Materialize the qualified common PPE components after native resource/path setup."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

BASE = Path(__file__).resolve().parent.parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def prepare(tree, soc):
    lock = json.loads((BASE / 'core/ipv4-source.lock.json').read_text())
    outputs = {}
    for name, value in lock['owned'].items():
        raw = (BASE / 'core' / name).read_bytes()
        path = tree / ('drivers/net/mediatek-ppe' if name.startswith('mtk_ppe_native_hw.') else 'include/linux') / name
        if sha(raw) != value or path.exists() or any(p.is_symlink() for p in (path, *path.parents)):
            raise ValueError('native core input/target differs: ' + name)
        outputs[path] = raw
    for name in ('mtk_ppe_mdma_tx.h', 'mtk_ppe_mdma_entry.h'):
        path = tree / 'include/linux' / name
        if path.exists() or any(p.is_symlink() for p in (path, *path.parents)):
            raise ValueError('native MDMA target exists or is a symlink')
        outputs[path] = (BASE / 'mdma' / name).read_bytes()
    for path, raw in outputs.items():
        path.write_bytes(raw)
    receipts = {'ipv4': {str(path.relative_to(tree)): sha(raw) for path, raw in outputs.items()}}
    receipts['rule'] = runpy.run_path(str(BASE / 'core/prepare-flow-rule.py'))['prepare'](tree, soc)
    receipts['engine'] = runpy.run_path(str(BASE / 'core/prepare-native-flow.py'))['prepare'](tree)
    receipts['frontend'] = runpy.run_path(str(BASE / 'core/prepare-native-ft.py'))['prepare'](tree, soc)
    return {'version': 1, 'soc': soc, 'components': receipts, 'hardware-qualified': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tree', type=Path, required=True)
    parser.add_argument('--soc', choices=('mt6890', 'mt6990'), required=True)
    parser.add_argument('--receipt', type=Path, required=True)
    args = parser.parse_args()
    if args.receipt.exists():
        raise ValueError('native core receipt exists')
    args.receipt.write_text(json.dumps(prepare(args.tree, args.soc), indent=2) + '\n')
