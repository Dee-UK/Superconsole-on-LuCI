#!/usr/bin/env python3
"""Install the pinned product driver into an admitted, generated Linux source tree."""
import argparse
import json
from pathlib import Path
import runpy

BASE = Path(__file__).resolve().parent
API = runpy.run_path(str(BASE / 'prepare.py'))
SOURCE = API['SOURCE']
PREFIX = 'drivers/net/wireless/realtek/rtl8189es'


def plan(tree, driver, lock):
    before = SOURCE['inventory'](tree)
    if SOURCE['identity'](before) != lock['linux-input-inventory-sha256']:
        raise ValueError('complete Linux source differs before RTL integration')
    source = API['inventory'](driver)
    if SOURCE['identity'](source) != lock['driver-input-inventory-sha256']:
        raise ValueError('complete product driver differs before RTL integration')
    changes = {}
    for name, row in lock['parents'].items():
        path = SOURCE['safe_file'](tree, name)
        raw = path.read_bytes()
        if SOURCE['digest'](raw) != row['before']:
            raise ValueError('parent preimage differs')
        old, new = row['anchor'].encode(), row['replacement'].encode()
        if raw.count(old) != 1:
            raise ValueError('parent anchor is not unique')
        changes[name] = (raw.replace(old, new), before[name]['mode'])
        if SOURCE['digest'](changes[name][0]) != row['after']:
            raise ValueError('parent postimage differs')
    for name, row in source.items():
        dest = PREFIX + '/' + name
        SOURCE['safe_file'](tree, dest)
        if dest in before:
            raise ValueError('RTL source destination already exists')
        changes[dest] = (SOURCE['safe_file'](driver, name).read_bytes(), 0o755 if row['executable'] else 0o644)
    raw = (BASE / 'selection.Kconfig').read_bytes()
    if SOURCE['digest'](raw) != lock['selection-kconfig-sha256']:
        raise ValueError('owned SDIO selection differs')
    changes[PREFIX + '/Kconfig'] = (raw, 0o644)
    expected = dict(before)
    for name, (raw, mode) in changes.items():
        expected[name] = {'sha256': SOURCE['digest'](raw), 'mode': mode, 'type': 'file'}
    if SOURCE['identity'](expected) != lock['linux-output-inventory-sha256']:
        raise ValueError('complete integrated source postimage differs')
    return before, expected, changes


def install(tree, driver, lock):
    before, expected, changes = plan(tree, driver, lock)
    # Only generated job sources are writable. All inputs and prospective changes
    # have been verified before the first write; unrelated entries are preserved.
    for name, (raw, mode) in changes.items():
        path = SOURCE['safe_file'](tree, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        path.chmod(mode)
    if SOURCE['inventory'](tree) != expected:
        raise ValueError('integrated Linux source differs from complete prospective inventory')
    return {'version': 1, 'scope': 'Pinned selectable RTL8189ES source integration only',
            'linux-input-inventory-sha256': SOURCE['identity'](before),
            'driver-input-inventory-sha256': lock['driver-input-inventory-sha256'],
            'linux-output-inventory-sha256': SOURCE['identity'](expected),
            'linux-output-entries': len(expected), 'driver-source-files': len(API['inventory'](driver)),
            'parents': lock['parents'], 'selection-kconfig-sha256': lock['selection-kconfig-sha256'],
            'firmware-assembly-admitted': False, 'hardware-qualified': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('tree', 'driver', 'receipt'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    if args.receipt.exists():
        raise ValueError('source integration receipt exists')
    lock = json.loads((BASE / 'integration.lock.json').read_text())
    args.receipt.write_text(json.dumps(install(args.tree, args.driver, lock), indent=2) + '\n')
