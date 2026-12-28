#!/usr/bin/env python3
"""Close the pinned MT6890 memory Kbuild dependencies in a fresh generated K1 tree."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parents[1]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def complete(kernel, donor, lock, memory):
    planned = {}
    for row in memory:
        if digest((kernel / row['path']).read_bytes()) != row['adapted_sha256']:
            raise ValueError('memory conversion not verified: ' + row['path'])
    for name, expected in lock['imports'].items():
        data = (donor / name).read_bytes()
        if digest(data) != expected:
            raise ValueError('unexpected memory dependency: ' + name)
        planned[name] = data
    for name, adaptation in lock.get('adaptations', {}).items():
        if name not in planned and name not in {row['path'] for row in memory}:
            raise ValueError('unverified memory adaptation input: ' + name)
        data = planned[name] if name in planned else (kernel / name).read_bytes()
        for old, new in adaptation['replacements']:
            old, new = old.encode(), new.encode()
            if data.count(old) != 1:
                raise ValueError('unexpected memory adaptation context: ' + name)
            data = data.replace(old, new)
        if digest(data) != adaptation['after_sha256']:
            raise ValueError('unexpected adapted memory dependency: ' + name)
        planned[name] = data
    for name, expected in lock['parents'].items():
        before = (kernel / name).read_bytes()
        if digest(before) != expected:
            raise ValueError('unexpected Kbuild parent: ' + name)
        if name.endswith('Kconfig'):
            anchor = b'source "drivers/memory/samsung/Kconfig"'
            if before.count(anchor) != 1:
                raise ValueError('memory Kconfig anchor is not unique')
            planned[name] = before.replace(anchor,
                b'if ARCH_MEDIATEK\nsource "drivers/memory/mediatek/Kconfig"\nendif\n\n' + anchor)
        else:
            planned[name] = before + b'\nobj-$(CONFIG_ARCH_MEDIATEK) += mediatek/\n'
    changes = {}
    for name, data in planned.items():
        path = kernel / name
        if path.is_symlink():
            raise ValueError('refusing memory dependency symlink: ' + name)
        changes[name] = {'before_sha256': digest(path.read_bytes()) if path.exists() else None,
                         'after_sha256': digest(data)}
    for name, data in planned.items():
        path = kernel / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return changes


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--kernel', required=True, type=Path)
    p.add_argument('--donor', required=True, type=Path)
    p.add_argument('--receipt', required=True, type=Path)
    a = p.parse_args()
    if a.receipt.exists():
        raise ValueError('receipt already exists')
    lock_path = BASE / 'memory-closure.lock.json'
    lock = json.loads(lock_path.read_text())
    rows = json.loads((BASE / 'source.lock.json').read_text())['memory']['files']
    result = {'stage':'memory-kbuild-closure', 'recipe_sha256':digest(Path(__file__).read_bytes()),
              'lock_sha256':digest(lock_path.read_bytes()),
              'changes':complete(a.kernel, a.donor, lock, rows)}
    temporary = a.receipt.with_suffix('.tmp')
    with temporary.open('x') as receipt:
        receipt.write(json.dumps(result, indent=2)+'\n')
    temporary.replace(a.receipt)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as e:
        sys.exit(str(e))
