#!/usr/bin/env python3
"""Inspect one exact retained legacy object; never admit a new module or kernel."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

BASE = Path(__file__).resolve().parents[1]
common = runpy.run_path(str(BASE.parent/'common/tools/verify-cohort.py'))


def inspect(raw, reference):
    if len(raw) != reference['bytes'] or hashlib.sha256(raw).hexdigest() != reference['sha256']:
        raise ValueError('not the exact retained reference object')
    strong, weak, info = common['unversioned_module'](raw)
    if strong != set(reference['imports']) or weak:
        raise ValueError('reference imports differ')
    if info['name'] != [reference['name']] or info['vermagic'] != [reference['vermagic']]:
        raise ValueError('reference ELF identity differs')
    if info.get('depends') != [''] or info.get('license') != ['GPL']:
        raise ValueError('reference metadata differs')
    blobs = common['sections'](raw)
    envelope = blobs['.gnu.linkonce.this_module']
    expected = bytearray(reference['module-envelope-bytes'])
    name = reference['name'].encode()
    offset = reference['module-name-offset']
    expected[offset:offset+len(name)] = name
    if envelope != expected:
        raise ValueError('reference module envelope differs')
    return {'contract-version': 1, 'scope': 'exact historical scalar/logging reference inspection only',
            'architecture': 'aarch64', 'elf': 'ELF64 little-endian relocatable',
            'reference-sha256': reference['sha256'], 'bytes': len(raw),
            'vermagic': info['vermagic'][0], 'imports': sorted(strong),
            'symbol-crc-validations': 0, 'module-envelope-bytes': len(envelope),
            'historical-acceptance': reference['historical-acceptance'],
            'new-module-admission': False, 'kernel-replacement': False,
            'hardware-accessed': False, 'deployment-authorised': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--module', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or any(n.is_symlink() for n in (a.module, *a.module.parents)):
        raise ValueError('existing output or symlink input')
    lock = json.loads((BASE/'reference.lock.json').read_text())
    result = inspect(a.module.read_bytes(), lock['minimal-module'])
    result['kernel'] = lock['kernel']
    result['kernel-image-verified-in-this-inspection'] = False
    result['limits'] = lock['limits']
    a.output.write_text(json.dumps(result, indent=2)+'\n')
