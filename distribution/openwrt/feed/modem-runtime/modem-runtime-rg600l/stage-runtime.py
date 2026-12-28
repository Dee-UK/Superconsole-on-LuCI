#!/usr/bin/env python3
"""Verify each approved private r43 ELF and stage it in a package-local tree."""
import argparse
import hashlib
import json
from pathlib import Path
import tarfile


def stage(reference, archive, output):
    contract = json.loads(reference.read_text())
    want = contract['files']
    output.mkdir(parents=True)
    with tarfile.open(archive, 'r:') as payload:
        members = payload.getmembers()
        if len(members) != len(want) or {m.name for m in members} != set(want):
            raise ValueError('runtime archive files differ from the reference inventory')
        for member in members:
            expected = want[member.name]
            if not member.isfile() or member.size != expected['bytes']:
                raise ValueError(f'{member.name}: unexpected type or length')
            data = payload.extractfile(member).read()
            if hashlib.sha256(data).hexdigest() != expected['sha256']:
                raise ValueError(f'{member.name}: private ELF hash differs')
            dest = output / member.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            dest.chmod(0o755 if member.name.startswith('usr/bin/') else 0o644)

    for source, target in contract['aliases'].items():
        link = output / source
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(Path(target).name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('reference', 'archive', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    stage(args.reference, args.archive, args.output)
