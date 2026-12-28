#!/usr/bin/env python3
"""Prepare the existing core/set composition and build only its corrected modules."""
import argparse
import json
from pathlib import Path
import re
import runpy
import shutil

BASE = Path(__file__).resolve().parent
ASM = runpy.run_path(str(BASE/'link-reference-modules.py'))
CORE = ASM['CORE']; sha = ASM['sha']


def build(a):
    k = a.source.resolve(); out = a.out.resolve(); out.mkdir(parents=True, exist_ok=False)
    manifest = json.loads((a.reference/'manifest.json').read_text())
    report = json.loads(ASM['release_artifact'](a.reference, manifest, a.report).read_text())
    config = ASM['release_artifact'](a.reference, manifest, a.config).read_bytes()
    image = a.image.read_bytes()
    if (sha(config) != report['configuration-sha256'] or report['kernel-image-sha256'] != sha(image)
            or report['new-module-admission'] is not False): raise ValueError('matching source reference required')
    preparations = {}
    preparations['namespace'] = CORE['PREPARE']['prepare'](k, json.loads((BASE/'namespace-source.lock.json').read_text()))
    preparations['sets'] = runpy.run_path(str(BASE/'prepare-sets.py'))['prepare'](k, a.patches, json.loads((BASE/'sets-source.lock.json').read_text()))
    preparations['device'] = runpy.run_path(str(BASE/'prepare-device.py'))['prepare'](k, json.loads((BASE/'device-after-sets.lock.json').read_text()))
    # The correction affects the core's exit body only. Route/FIB expression
    # compilation is independent and is not repeated in this bounded build.
    unload = runpy.run_path(str(BASE/'check-unload.py'))
    regression = unload['check'](k/'net/netfilter/nf_tables_api.c', False)
    (out/'unload-regression.json').write_text(json.dumps(regression, indent=2)+'\n')
    preparations['lifetime'] = runpy.run_path(str(BASE/'prepare-lifetime.py'))['prepare'](k)
    (out/'source-preparation.json').write_text(json.dumps(preparations, indent=2)+'\n')
    (k/'.config').write_bytes(config)
    make = ['make', '-C', str(k), 'ARCH=arm64', 'HOSTCC=cc', 'CC=cc', 'LD=ld']
    CORE['run'](make+['olddefconfig', 'modules_prepare'], out/'prepare.log')
    if sha((k/'.config').read_bytes()) != sha(config): raise ValueError('qualified configuration changed')
    rows, magic, record_size = ASM['provider_metadata'](image, a.providers)
    (k/'Module.symvers').write_text(rows)
    modules = out/'modules'; modules.mkdir()
    # Let normal Kbuild path expansion run. A command-line obj-m override would
    # also override its internal prefixing and leave bare, unbuildable targets.
    # Reuse the canonical member definitions instead of maintaining another list.
    (modules/'Makefile').write_text('include '+str(k/'net/netfilter/Makefile')+
                                   '\nobj-y :=\nobj-m := nf_tables.o nf_tables_set.o\n')
    for path in (k/'net/netfilter').iterdir():
        if path.is_file() and path.suffix in ['.c', '.h', '.S']:
            (modules/path.name).symlink_to(path)
    CORE['run'](make+['M='+str(modules),
                     'KCFLAGS=-DSC_NFT_STOCK_54_REFERENCE -DSC_NFT_UKL_54_OFFLINE',
                     '-j'+str(a.jobs), 'modules'], out/'modules.log')
    for log in [out/'prepare.log', out/'modules.log']:
        if re.search(r'\b(?:WARNING|ERROR):|: (?:warning|error|fatal error):', log.read_text()):
            raise ValueError('native module compiler diagnostic: '+log.name)
    result = {}
    for name in ['nf_tables', 'nf_tables_set']:
        raw = (modules/(name+'.ko')).read_bytes()
        strong, weak, meta = CORE['ELF']['unversioned_module'](raw)
        sections = CORE['ELF']['sections'](raw)
        if meta['name'] != [name] or meta['vermagic'] != magic or len(sections['.gnu.linkonce.this_module']) != record_size:
            raise ValueError('retained module metadata differs')
        if '__this_module' in strong|weak: raise ValueError('module envelope unresolved')
        if name == 'nf_tables' and ('flush_work' not in strong or 'cancel_work_sync' in strong):
            raise ValueError('corrected complete core must drain, not cancel, its destruction work')
        for suffix in ['.ko', '.mod.c', '.mod.o']: shutil.copyfile(modules/(name+suffix), out/(name+suffix))
        result[name] = {'sha256': sha(raw), 'depends': meta.get('depends', []), 'strong-imports': len(strong)}
    shutil.copyfile(modules/'Module.symvers', out/'Module.symvers')
    if (k/'arch/arm64/boot/Image').exists(): raise ValueError('unexpected replacement Image')
    receipt = {'version': 1, 'scope': 'Corrected core/set native source modules; no target trial or full fw4 admission',
               'source-reference-build': manifest['build_id'], 'source-reference-manifest-sha256': sha((a.reference/'manifest.json').read_bytes()),
               'configuration-sha256': sha(config), 'modules': result, 'compiler-warning-count': 0,
               'unload-regression-cases': 12, 'original-pending-work-leak-reproduced': True,
               'module-producer': 'unmodified upstream Kbuild/modpost', 'symbol-CRC-validations': 0,
               'new-module-admission': False, 'full-fw4-qualified': False, 'hardware-accessed': False}
    (out/'core-lifetime.json').write_text(json.dumps(receipt, indent=2)+'\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ['source', 'reference', 'image', 'providers', 'patches', 'out']: p.add_argument('--'+name, type=Path, required=True)
    for name in ['report', 'config']: p.add_argument('--'+name, required=True)
    p.add_argument('--jobs', type=int, default=2); a = p.parse_args()
    if not 1 <= a.jobs <= 3: raise ValueError('bounded native compilation jobs required')
    build(a)
