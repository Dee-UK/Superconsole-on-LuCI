#!/usr/bin/env python3
"""Verify exact stock dependency binaries and positive export/import references."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

BASE = Path(__file__).resolve().parents[1]
KERNEL = runpy.run_path(str(BASE/'tools/inspect-exports.py'))
ELF = runpy.run_path(str(BASE.parent/'common/tools/verify-cohort.py'))
EXPORTS = runpy.run_path(str(BASE.parent/'common/tools/module-exports.py'))
sha = lambda b: hashlib.sha256(b).hexdigest()


def inspect(image, directory):
    lock = json.loads((BASE/'stock-netfilter-reference.lock.json').read_text())
    if sha(image) != lock['kernel-image-sha256'] or {p.name for p in directory.iterdir()} != set(lock['files']):
        raise ValueError('exact retained kernel and stock provider inventory required')
    owners = {}; imports = {}; binaries = {}
    for name, pin in lock['files'].items():
        path = directory/name
        if any(p.is_symlink() for p in [path, *path.parents]) or not path.is_file():
            raise ValueError('ordinary stock provider file required')
        raw = path.read_bytes()
        if sha(raw) != pin['sha256'] or len(raw) != pin['bytes']:
            raise ValueError('stock dependency identity differs: '+name)
        strong, weak, meta = ELF['unversioned_module'](raw); sections = ELF['sections'](raw)
        exports = EXPORTS['exports'](raw) if any(sections.get(k) for k in ['__ksymtab', '__ksymtab_gpl']) else {}
        if (exports != pin['exports'] or sorted(strong|weak) != pin['imports']
                or meta['vermagic'] != pin['vermagic'] or meta.get('depends', []) != pin['depends']):
            raise ValueError('native stock provider metadata/API differs: '+name)
        for symbol in exports:
            if symbol in owners: raise ValueError('conflicting stock dependency exports')
            owners[symbol] = name
        imports[name] = sorted(strong|weak); binaries[name] = pin['sha256']
    requested = sorted({n for values in imports.values() for n in values})
    native = KERNEL['inspect'](image, requested)['selected-api']
    missing = sorted(n for n in requested if native[n]['status'] != 'native-export-observed' and n not in owners)
    if missing or missing != lock['unclosed-provider-imports']:
        raise ValueError('unclosed stock provider imports')
    return {'version': 1, 'reference-id': lock['reference-id'], 'kernel-image-sha256': sha(image),
            'binaries': binaries, 'exports': owners, 'all-stock-import-names-accounted-for': True,
            'export-count': len(owners), 'module-count': len(binaries), 'symbol-crc-validations': 0,
            'scope': 'Exact stock binary dependency/export reference only; not a C layout or loader admission',
            'new-module-admission': False, 'hardware-accessed': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image', type=Path, required=True); p.add_argument('--providers', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True); a = p.parse_args()
    if a.out.exists(): raise ValueError('preserve existing provider evidence')
    a.out.write_text(json.dumps(inspect(a.image.read_bytes(), a.providers.resolve()), indent=2)+'\n')
