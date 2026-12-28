#!/usr/bin/env python3
"""Wrap an admitted E5 rootfs_a.ubi as a sysupgrade image (base-files/lib/upgrade/rootfs_a.sh).

  pack-sysupgrade.py CANDIDATE_DIR OUT.bin [BOOT_A_SIGNED.img]

CANDIDATE_DIR is an image assembly: admission.json, root.squashfs, rootfs_a.ubi and tree/.
With the signed boot image of the same candidate, the kernel can be upgraded too.
"""
import hashlib
import io
import json
import re
import runpy
import sys
import tarfile
from pathlib import Path

SIGNING = Path(__file__).resolve().parents[3] / 'distribution/openwrt/targets/common/sign-lk-boot.py'
BOOT_BYTES = 33554432     # the whole of boot_a, so that it reads back exactly


def main(candidate, out, signed=None):
    c = Path(candidate)
    admission = json.loads((c / 'admission.json').read_text())
    if admission['device'] != 'e5-250ma' or admission['findings']:
        raise SystemExit('not a clean E5-250MA admission')
    squashfs = (c / 'root.squashfs').read_bytes()
    if hashlib.sha256(squashfs).hexdigest() != admission['squashfs_sha256']:
        raise SystemExit('root.squashfs differs from its admission')
    ubi = (c / 'rootfs_a.ubi').read_bytes()
    if hashlib.sha256(ubi).hexdigest() != admission['ubi']['sha256']:
        raise SystemExit('rootfs_a.ubi differs from its admission')
    root = squashfs + b'\0' * (-len(squashfs) % 4096)       # image.toml static_alignment
    notes = (c / 'tree/lib/kernel-identity/notes.sha256').read_text().strip()
    if not re.fullmatch('[0-9a-f]{64}', notes):
        raise SystemExit('no kernel identity in the root')
    files = [('rootfs_a.ubi', ubi)]
    extra = {}
    if signed:
        boot = Path(signed).read_bytes()
        unsigned = runpy.run_path(str(SIGNING))['split_signed'](boot)['unsigned']
        if hashlib.sha256(unsigned).hexdigest() != admission['boot']['sha256'] or len(boot) > BOOT_BYTES:
            raise SystemExit('the signed kernel is not the one admitted with this root')
        boot = boot.ljust(BOOT_BYTES, b'\xff')
        files.append(('boot_a.img', boot))
        extra['boot_sha256'] = hashlib.sha256(boot).hexdigest()
    control = ''.join(f'{k}={v}\n' for k, v in {
        'device': 'e5-250ma',
        'kernel_notes_sha256': notes,
        'ubi_sha256': hashlib.sha256(ubi).hexdigest(),
        'root_bytes': len(root),
        'root_sha256': hashlib.sha256(root).hexdigest(),
        **extra,
    }.items())
    with tarfile.open(out, 'w', format=tarfile.USTAR_FORMAT) as t:
        for name, data in [('CONTROL', control.encode()), *files]:
            i = tarfile.TarInfo(f'sysupgrade-e5-250ma/{name}')
            i.size, i.mode = len(data), 0o644
            t.addfile(i, io.BytesIO(data))
    print(control + f'image_sha256={hashlib.sha256(Path(out).read_bytes()).hexdigest()}')


if __name__ == '__main__':
    if len(sys.argv) not in (3, 4):
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
