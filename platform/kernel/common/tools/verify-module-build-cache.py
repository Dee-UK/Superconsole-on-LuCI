#!/usr/bin/env python3
"""Verify pinned native generated Kbuild inputs; never admit modules or hardware."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

SOURCE = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'source/compose.py'))
sha = lambda raw: hashlib.sha256(raw).hexdigest()
REQUIRED = {'.config', 'Makefile', 'Module.symvers', 'include/generated/autoconf.h',
            'include/config/auto.conf', 'include/config/kernel.release',
            'include/generated/utsrelease.h', 'scripts/mod/modpost',
            'scripts/basic/fixdep', 'scripts/module.lds'}


def verify(source, output, receipt, manifest, cohort):
    if manifest.get('version') != 1 or manifest.get('scope') != 'native-generated-module-build-input':
        raise ValueError('unknown native module cache contract')
    origin = manifest['origin']
    if (origin.get('status') != 'succeeded' or origin.get('clean-source') is not True or
            origin.get('independently-archived') is not True or
            origin.get('job') != cohort['build']['id'] or
            origin.get('source-commit') != cohort['build']['source-commit'] or
            origin.get('worker-definition-sha256') != cohort['build']['worker-definition-sha256']):
        raise ValueError('cache origin differs from the qualified native cohort')
    if any(p.is_symlink() for p in (receipt, *receipt.parents)):
        raise ValueError('symlink source receipt')
    raw = receipt.read_bytes()
    if sha(raw) != cohort['artifacts']['source-composition.json']:
        raise ValueError('source composition receipt differs from native cohort')
    expected = json.loads(raw)['composed_inventory_sha256']
    if SOURCE['identity'](SOURCE['inventory'](source)) != expected:
        raise ValueError('complete native source inventory differs')
    if manifest['source-inventory-sha256'] != expected:
        raise ValueError('cache and native source identities differ')
    actual = SOURCE['inventory'](output)
    if not REQUIRED <= actual.keys():
        raise ValueError('incomplete generated native Kbuild context')
    if actual != manifest['files'] or any(row['type'] != 'file' for row in actual.values()):
        raise ValueError('complete generated cache inventory differs')
    for name in ('kernel.config', 'Module.symvers'):
        relative = '.config' if name == 'kernel.config' else name
        if sha(SOURCE['safe_file'](output, relative).read_bytes()) != cohort['artifacts'][name]:
            raise ValueError('cache config/symvers differs from native cohort')
    config = (output / '.config').read_text().splitlines()
    if 'CONFIG_MODULES=y' not in config or 'CONFIG_MODVERSIONS=y' not in config:
        raise ValueError('exact CRC-enabled native module build context required')
    if ((output / 'include/config/kernel.release').read_text().strip() != cohort['kernel-release'] or
            manifest['kernel-release'] != cohort['kernel-release']):
        raise ValueError('cache native release differs')
    if (output / 'include/generated/utsrelease.h').read_text().strip() != '#define UTS_RELEASE "' + cohort['kernel-release'] + '"':
        raise ValueError('generated native release header differs')
    return {'version': 1, 'scope': 'Pinned generated native Kbuild inputs only; not a toolchain or module admission',
            'cohort-id': cohort['cohort-id'], 'origin-job': origin['job'],
            'kernel-release': cohort['kernel-release'],
            'complete-source-inventory-sha256': expected,
            'generated-files-verified': len(actual),
            'config-and-symvers-match-native-cohort': True,
            'subsequent-module-crc-and-source-verification-required': True,
            'new-module-admission': False, 'firmware-assembly-admitted': False,
            'hardware-qualified': False, 'deployment-authorised': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'output', 'source-receipt', 'manifest', 'cohort', 'report'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    if args.report.exists():
        raise ValueError('cache admission report already exists')
    report = verify(args.source, args.output, args.source_receipt,
                    json.loads(args.manifest.read_text()), json.loads(args.cohort.read_text()))
    args.report.write_text(json.dumps(report, indent=2) + '\n')
