#!/usr/bin/env python3
"""Prepare mandatory native calibration consumption without a board filename."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import shutil

BASE = Path(__file__).resolve().parent
API = runpy.run_path(str(BASE / 'prepare.py'))
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def transform(contents, headers, operations, pins):
    result = dict(contents)
    for name, row in pins.items():
        if 'before' in row and sha(result.get(name, b'')) != row['before']:
            raise ValueError('calibration source preimage differs: ' + name)
    for operation in operations:
        name = operation['path']
        if name not in pins or 'before' not in pins[name]:
            raise ValueError('unlocked calibration operation')
        old, new = operation['before'].encode(), operation['after'].encode()
        prefix, segment = b'', result[name]
        scope = operation.get('scope-after')
        if scope is not None:
            marker = scope.encode()
            if not marker or segment.count(marker) != 1:
                raise ValueError('source hook scope is not unique: ' + name)
            split = segment.index(marker) + len(marker)
            prefix, segment = segment[:split], segment[split:]
        if not old or segment.count(old) != 1:
            raise ValueError('calibration source hook is not unique: ' + name)
        result[name] = prefix + segment.replace(old, new)
    for name, raw in headers.items():
        if name in result or name not in pins or 'before' in pins[name]:
            raise ValueError('calibration header would overwrite source')
        result[name] = raw
    if set(result) != set(pins):
        raise ValueError('calibration source inventory differs')
    for name, row in pins.items():
        if sha(result[name]) != row['after']:
            raise ValueError('calibration source postimage differs: ' + name)
    return result


def prepare(source, tree, lock, operations, headers):
    if tree.exists() or tree.is_symlink():
        raise ValueError('fresh calibrated driver workspace required')
    if any(p.is_symlink() for p in (source, *source.parents)):
        raise ValueError('symlink calibration source')
    before = API['inventory'](source)
    if API['SOURCE']['identity'](before) != lock['input-inventory-sha256']:
        raise ValueError('complete API-port source inventory differs')
    if sha((json.dumps(operations, indent=2) + '\n').encode()) != lock['operations-sha256']:
        raise ValueError('calibration operations identity differs')
    original = {name: API['SOURCE']['safe_file'](source, name).read_bytes()
                for name, row in lock['files'].items() if 'before' in row}
    changed = transform(original, headers, operations['operations'], lock['files'])
    expected = dict(before)
    for name, raw in changed.items():
        expected[name] = {'sha256': sha(raw), 'executable': before.get(name, {}).get('executable', False)}
    if API['SOURCE']['identity'](expected) != lock['output-inventory-sha256']:
        raise ValueError('complete calibration postimage inventory differs')
    tree.mkdir(parents=True)
    for name, row in expected.items():
        output = API['SOURCE']['safe_file'](tree, name)
        output.parent.mkdir(parents=True, exist_ok=True)
        if name in changed:
            output.write_bytes(changed[name])
        else:
            shutil.copyfile(API['SOURCE']['safe_file'](source, name), output)
        output.chmod(0o755 if row['executable'] else 0o644)
    if API['inventory'](tree) != expected:
        raise ValueError('written calibration source differs')
    return {'version': 1, 'scope': 'Mandatory native per-unit calibration source preparation only',
            'input-inventory-sha256': lock['input-inventory-sha256'],
            'output-inventory-sha256': lock['output-inventory-sha256'],
            'operations-sha256': lock['operations-sha256'], 'files': lock['files'],
            'calibration-contract-sha256': lock.get('calibration-contract-sha256'),
            'native-property': 'realtek,calibration-firmware',
            'property-device': 'Actual native SDIO function device; matching board binding still required',
            'missing-or-invalid-input': 'Refuse before adapter registration; no efuse/OTP writer or default profile',
            'native-compiler-qualified': False, 'firmware-assembly-admitted': False,
            'hardware-qualified': False, 'deployment-authorised': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'tree', 'receipt'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    if args.receipt.exists():
        raise ValueError('calibration source receipt already exists')
    lock = json.loads((BASE / 'calibration.source.lock.json').read_text())
    if sha((BASE / 'calibration/contract-v1.json').read_bytes()) != lock['calibration-contract-sha256']:
        raise ValueError('native calibration contract identity differs')
    operations = json.loads((BASE / 'calibration-operations.json').read_text())
    headers = {'include/' + name: (BASE / 'calibration' / name).read_bytes()
               for name in ('rtl8189es_factory.h', 'rtl8189es_factory_adapter.h')}
    receipt = prepare(args.source, args.tree, lock, operations, headers)
    args.receipt.write_text(json.dumps(receipt, indent=2) + '\n')
