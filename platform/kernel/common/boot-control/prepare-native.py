#!/usr/bin/env python3
"""Install owned sources for direct native API compilation, without selection."""
import argparse
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
FILES = ['lk-ab0.c', 'lk-ab0.h', 'transaction.c', 'transaction.h', 'control.c',
         'control.h', 'native-nvmem.c', 'native-nvmem.h']


def prepare(root):
    destination = root/'drivers/nvmem'
    if not (destination/'Makefile').is_file(): raise ValueError('native NVMEM source directory required')
    pending = {}
    for name in FILES:
        p = destination/name
        if p.exists() or p.is_symlink() or any(n.is_symlink() for n in p.parents):
            raise ValueError('owned boot-control source would replace an input: '+name)
        pending[p] = (BASE/name).read_bytes()
    # Validate all destinations before copying; no Kconfig/Makefile/config/DT edits.
    for p, raw in pending.items(): p.write_bytes(raw)
    return {'version': 1, 'source-sha256': {p.name: hashlib.sha256(raw).hexdigest() for p, raw in pending.items()},
            'installation-purpose': 'Direct built-in object/API compilation only',
            'Kconfig-Makefile-config-or-DT-changed': False, 'NAND-source-or-MTD-flags-changed': False,
            'native-NAND-backend-implemented': False, 'profile-activated': False, 'hardware-accessed': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tree', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    a = parser.parse_args()
    if a.out.exists(): raise ValueError('preserve earlier API-source evidence')
    a.out.write_text(json.dumps(prepare(a.tree.resolve()), indent=2)+'\n')
