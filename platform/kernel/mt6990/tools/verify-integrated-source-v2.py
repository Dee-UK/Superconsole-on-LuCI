#!/usr/bin/env python3
"""Admit a prepared tree as mt6990-integrated-source-v2: its complete inventory must equal
integrated-2-source.lock.json, and every declared stage file must carry its locked
postimage. Writes the same source-input proof shape as verify-integrated-source.py."""
import argparse
import json
import runpy
from pathlib import Path

SOURCE = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'common/source/compose.py'))


def verify(entries, lock):
    if len(entries) != lock['source-entries'] or SOURCE['identity'](entries) != lock['source-inventory-sha256']:
        raise ValueError('complete integrated.2 source differs')
    for name, row in lock['files'].items():
        if entries.get(name, {}).get('sha256') != row['after']:
            raise ValueError('declared stage postimage differs: ' + name)
    return {'version': 1, 'source-id': lock['source-id'],
            'source-inventory-sha256': lock['source-inventory-sha256'], 'source-entries': len(entries),
            'input-source-id': lock['input']['source-id'],
            'input-source-inventory-sha256': lock['input']['source-inventory-sha256'],
            'declared-stage-files': len(lock['files']), 'undeclared-source-changes': False,
            'full-kernel-link-qualified': False, 'firmware-admitted': False, 'hardware-qualified': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    for n in ['tree', 'lock', 'receipt']:
        p.add_argument('--' + n, type=Path, required=True)
    p.add_argument('--ccci-control', type=Path)
    a = p.parse_args()
    if a.receipt.exists():
        raise ValueError('preserve sealed source evidence')
    entries = SOURCE['inventory'](a.tree)
    result = verify(entries, json.loads(a.lock.read_text()))
    if a.ccci_control:
        # Admit the sealed v2 inventory above. Only this file may differ
        # when the compiler checks the complete prepared tree after link.
        soc = Path(__file__).resolve().parents[1]
        overlay = json.loads((soc / 'bsp-overlay.lock.json').read_text())
        stage = runpy.run_path(str(a.ccci_control))
        changes = stage['prepare'](a.tree, SOURCE, overlay)
        for path, digest in changes.items():
            entries[path]['sha256'] = digest
        result['ccci-control'] = changes
        result['prepared-inventory-sha256'] = SOURCE['identity'](entries)
    a.receipt.write_text(json.dumps(result, indent=2) + '\n')
