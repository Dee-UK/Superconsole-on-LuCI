#!/usr/bin/env python3
"""Emit Linux's minimal early-root layout for a native block-root handoff."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import stat


def root_layout():
    # Same nodes, ownership and permissions as Linux usr/default_cpio_list.
    # No /init: the kernel retains its normal root device/filesystem handoff.
    archive = runpy.run_path(str(Path(__file__).with_name('prepare-ubi-bootstrap.py')))['archive']
    rows = []
    for inode, (name, mode, major, minor) in enumerate([
            ('dev', stat.S_IFDIR | 0o755, 0, 0),
            ('dev/console', stat.S_IFCHR | 0o600, 5, 1),
            ('root', stat.S_IFDIR | 0o700, 0, 0)], 1):
        rows.append([name, [inode, mode, 0, 0, 2 if stat.S_ISDIR(mode) else 1,
                           0, 0, 0, 0, major, minor, 0, 0], b''])
    return archive(rows)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--receipt', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.receipt.exists():
        raise ValueError('output exists')
    raw = root_layout()
    with a.output.open('xb') as f:
        f.write(raw)
    a.receipt.write_text(json.dumps({
        'scope': 'Native minimal early-root layout; no init, firmware, keys or storage policy',
        'output-sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw),
        'layout': 'Linux usr/default_cpio_list',
        'members': ['dev', 'dev/console', 'root'],
        'kernel-native-root-handoff': True,
        'hardware-qualified': False, 'deployment-authorised': False}, indent=2) + '\n')
