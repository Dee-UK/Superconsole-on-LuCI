#!/usr/bin/env python3
"""Read a retained native build's ELF/bootstrap/source evidence, never mutate it."""
import argparse
import base64
import hashlib
import json
from pathlib import Path, PurePosixPath
import runpy

BASE = Path(__file__).resolve().parents[1]
COMMON = BASE.parent / 'common'
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def derive(workspace, profile, sources, firmware_lock=None):
    work, artifacts = workspace / 'work', workspace / 'artifacts'
    actual = {}
    for name in sorted(sources):
        relative = PurePosixPath(name)
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('unsafe source evidence path')
        path = work / 'source/linux' / name
        if any(parent.is_symlink() for parent in (path, *path.parents)):
            raise ValueError('source evidence is a symlink')
        actual[name] = sha(path.read_bytes())
    if actual != sources:
        raise ValueError('postcompiler source differs from preparation')
    bootstrap = (work / 'product-bootstrap.cpio').read_bytes()
    embedded = (work / 'output/usr/initramfs_inc_data').read_bytes()
    describe = runpy.run_path(str(COMMON / 'tools/describe-kernel-identity.py'))['describe']
    notes, identity = describe((work / 'output/vmlinux').read_bytes(),
                               (artifacts / 'Image.gz').read_bytes(),
                               (artifacts / 'System.map').read_text(), bootstrap, embedded)
    lockfile = firmware_lock if firmware_lock is not None else BASE / 'alpha-firmware-inventory.lock.json'
    inventory = runpy.run_path(str(COMMON / 'tools/qualify-firmware-inventory.py'))['qualify'](
        work / 'source/linux', profile, json.loads(lockfile.read_text()), artifacts)
    inventory.update({'profile-sha256': sha((json.dumps(profile, indent=2) + '\n').encode()),
                      'lock-sha256': sha(lockfile.read_bytes())})
    return {'kernel-identity.json': identity, 'feature-firmware-inventory.json': inventory,
            'base64-files': {name: base64.b64encode(raw).decode() for name, raw in {
                'kernel.notes': notes, 'bootstrap.cpio': bootstrap,
                'bootstrap.embedded.zst': embedded}.items()}, 'actual-source-hashes': actual}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('workspace', 'profile', 'source-map', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--firmware-lock',type=Path,help='declared source inventory lock; default preserves existing cohorts')
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError('native derivation output already exists')
    result = derive(args.workspace, json.loads(args.profile.read_text()),
                    json.loads(args.source_map.read_text()),args.firmware_lock)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
