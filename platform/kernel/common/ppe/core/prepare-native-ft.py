#!/usr/bin/env python3
"""Materialize the native FT frontend against exact kernel and engine inputs."""
import argparse
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def prepare(tree, soc):
    lock = json.loads((BASE / 'native-ft-source.lock.json').read_text())
    expected = dict(lock['native'][soc])
    expected.update(lock['prepared-context'])
    expected.update(lock['prepared-native'][soc])
    for name, value in expected.items():
        path = tree / name
        if any(p.is_symlink() for p in (path, *path.parents)) or sha(path.read_bytes()) != value:
            raise ValueError('native FT dependency differs: ' + name)
    outputs = {}
    for name, value in lock['owned'].items():
        path = tree / 'drivers/net/mediatek-ppe' / name
        raw = (BASE / name).read_bytes()
        if path.exists() or any(p.is_symlink() for p in (path, *path.parents)) or sha(raw) != value:
            raise ValueError('native FT source/target differs: ' + name)
        outputs[path] = raw
    for path, raw in outputs.items():
        path.write_bytes(raw)
    return {'version': 1, 'contract': lock['contract'], 'soc': soc,
            'native': lock['native'][soc], 'prepared-context': lock['prepared-context'],
            'prepared-native': lock['prepared-native'][soc],
            'owned': lock['owned'], 'active-provider': False, 'hardware-qualified': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tree', type=Path, required=True)
    parser.add_argument('--soc', choices=('mt6890', 'mt6990'), required=True)
    parser.add_argument('--receipt', type=Path, required=True)
    args = parser.parse_args()
    if args.receipt.exists():
        raise ValueError('native FT receipt already exists')
    args.receipt.write_text(json.dumps(prepare(args.tree, args.soc), indent=2) + '\n')
