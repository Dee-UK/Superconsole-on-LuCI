#!/usr/bin/env python3
"""Prepare an exact reusable RTL8189ES API port in a fresh source workspace."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess

BASE = Path(__file__).resolve().parent
SOURCE = runpy.run_path(str(BASE.parents[1] / 'source/compose.py'))


def inventory(root):
    result = SOURCE['inventory'](root)
    if any(row['type'] != 'file' for row in result.values()):
        raise ValueError('only regular pinned driver sources admitted')
    # Git's executable bit is meaningful; group/owner extraction masks are not
    # source identity. Copying below normalizes the complete destination modes.
    return {name: {'sha256': row['sha256'], 'executable': bool(row['mode'] & 0o111)}
            for name, row in result.items()}


def prepare(upstream, patch, tree, lock):
    if tree.exists() or tree.is_symlink():
        raise ValueError('fresh driver workspace required')
    if any(p.is_symlink() for p in (upstream, *upstream.parents, patch, *patch.parents)):
        raise ValueError('symlink driver input')
    before = inventory(upstream)
    if SOURCE['identity'](before) != lock['upstream-inventory-sha256']:
        raise ValueError('complete pinned upstream inventory differs')
    if hashlib.sha256(patch.read_bytes()).hexdigest() != lock['port']['sha256']:
        raise ValueError('pinned native API patch differs')
    for name, row in lock['port']['files'].items():
        if before.get(name, {}).get('sha256') != row['before']:
            raise ValueError('native API preimage differs: ' + name)
    tree.mkdir(parents=True)
    for name, row in before.items():
        source = SOURCE['safe_file'](upstream, name)
        output = SOURCE['safe_file'](tree, name)
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, output)
        output.chmod(0o755 if row['executable'] else 0o644)
    result = subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-i', str(patch.resolve())],
                            cwd=tree, check=True, capture_output=True, text=True)
    if 'offset' in result.stdout or 'fuzz' in result.stdout:
        raise ValueError('native API patch did not apply at exact source locations')
    after = inventory(tree)
    changed = {name for name in before.keys() | after.keys() if before.get(name) != after.get(name)}
    if changed != set(lock['port']['files']):
        raise ValueError('unexpected native API source changes')
    for name, row in lock['port']['files'].items():
        if after[name]['sha256'] != row['after']:
            raise ValueError('native API postimage differs: ' + name)
    if SOURCE['identity'](after) != lock['ported-inventory-sha256']:
        raise ValueError('complete native API inventory differs')
    return {'version': 1, 'scope': 'Reusable RTL8189ES native API source preparation only',
            'upstream': lock['upstream'], 'port-sha256': lock['port']['sha256'],
            'upstream-inventory-sha256': SOURCE['identity'](before),
            'ported-inventory-sha256': SOURCE['identity'](after),
            'changed-files': lock['port']['files'], 'source-files': len(after),
            'matching-module-qualified': False, 'factory-calibration-qualified': False,
            'historical-cfg80211-lifecycle-identity-telemetry-repairs-applied': False,
            'firmware-assembly-admitted': False, 'hardware-qualified': False,
            'deployment-authorised': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('upstream', 'patch', 'tree', 'receipt'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    if args.receipt.exists():
        raise ValueError('source receipt already exists')
    lock = json.loads((BASE / 'source.lock.json').read_text())
    receipt = prepare(args.upstream, args.patch, args.tree, lock)
    args.receipt.write_text(json.dumps(receipt, indent=2) + '\n')
