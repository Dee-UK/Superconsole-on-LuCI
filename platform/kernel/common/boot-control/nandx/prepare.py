#!/usr/bin/env python3
"""Install only the read-only native NAND preflight; retain every mutation guard."""
import argparse
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
sha = lambda b: hashlib.sha256(b).hexdigest()


def transform(raw):
    lock = json.loads((BASE/'source.lock.json').read_text())
    if sha(raw) != lock['before']: raise ValueError('qualified NAND core preimage required')
    anchor = '\nstatic int write_pages('
    text = raw.decode()
    if text.count(anchor) != 1: raise ValueError('native NAND read/write boundary differs')
    text = text.replace(anchor, '\n#include "lk-ab0-preflight.inc"\n'+anchor, 1)
    if sha(text.encode()) != lock['after']: raise ValueError('NAND core postimage differs')
    return text.encode()


def prepare(tree, receipt):
    lock = json.loads((BASE/'source.lock.json').read_text()); core = tree/lock['source']
    copies = {core.with_name('lk-ab0-preflight.inc'): BASE/'preflight.inc',
              core.with_name('lk-ab0-nandx.h'): BASE/'preflight.h'}
    if receipt.exists() or any(p.is_symlink() for p in [core, *core.parents]):
        raise ValueError('preserve source and prior evidence')
    if any(p.exists() or p.is_symlink() for p in copies): raise ValueError('preserve existing NAND implementation')
    before = core.read_bytes(); after = transform(before)
    contents = {p: source.read_bytes() for p, source in copies.items()}
    for path, data in contents.items(): path.write_bytes(data)
    core.write_bytes(after)
    receipt.write_text(json.dumps({'version': 1, 'source': lock['source'], 'before': sha(before), 'after': sha(after),
                                  'owned-files': {p.name: sha(data) for p, data in contents.items()},
                                  'write-guards-MTD-flags-Kconfig-DT-unchanged': True,
                                  'native-transport-writer-implemented': False, 'hardware-accessed': False}, indent=2)+'\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--tree', type=Path, required=True)
    p.add_argument('--receipt', type=Path, required=True); a = p.parse_args(); prepare(a.tree, a.receipt)
