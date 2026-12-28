#!/usr/bin/env python3
"""Use standard Kbuild to link selected, already qualified reference objects.

The controller pins the input release archive. Its manifest is the sole artifact
inventory; the existing compiler report selects source objects and configuration.
This produces software evidence, never target loading or whole-ABI admission.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import shutil

BASE = Path(__file__).resolve().parent
CORE = runpy.run_path(str(BASE/'compile-reference.py'))
LICENSE = runpy.run_path(str(BASE.parent/'tools/inspect-export-license.py'))
STOCK = runpy.run_path(str(BASE.parent/'tools/inspect-stock-providers.py'))
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def release_artifact(release, manifest, name):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+', name) or name not in manifest['artifacts']:
        raise ValueError('artifact must be declared by the source release manifest')
    path = release/'artifacts'/name
    if path.is_symlink() or not path.is_file() or sha(path.read_bytes()) != manifest['artifacts'][name]:
        raise ValueError('source release artifact integrity differs: '+name)
    return path


def symbol_rows(native, stock):
    result = {}
    for name, item in native.items(): result[name] = ('vmlinux', item['GPL-only'], item['namespace'])
    for owner, exports in stock.items():
        for name, item in exports.items():
            if name in result: raise ValueError('ambiguous native/stock export ownership')
            result[name] = (owner, item['GPL-only'], item['namespace'])
    # MODVERSIONS=n: these zeros are modpost placeholders, not recovered CRCs.
    return ''.join('0x00000000\t'+name+'\t'+owner+'\t'+
                   ('EXPORT_SYMBOL_GPL' if gpl else 'EXPORT_SYMBOL')+'\t'+namespace+'\n'
                   for name, (owner, gpl, namespace) in sorted(result.items()))


def provider_metadata(image, providers):
    """One provider/ABI metadata source for prelinked and source-built modules."""
    native = LICENSE['inspect'](image)
    STOCK['inspect'](image, providers)
    stock_exports = {}; stock_meta = []
    for path in sorted(providers.glob('*.ko')):
        raw = path.read_bytes(); _, _, meta = CORE['ELF']['unversioned_module'](raw)
        sections = CORE['ELF']['sections'](raw)
        stock_meta.append((meta['vermagic'], len(sections['.gnu.linkonce.this_module'])))
        stock_exports[path.stem] = CORE['EXPORTS']['exports'](raw) if any(sections.get(n) for n in ['__ksymtab', '__ksymtab_gpl']) else {}
    if len(set((tuple(magic), size) for magic, size in stock_meta)) != 1:
        raise ValueError('retained provider module metadata differs')
    magic, record_size = stock_meta[0]
    return symbol_rows(native['exports'], stock_exports), magic, record_size


def candidate_providers(rows, release, names, report_name, source_manifest_sha, config_sha, magic, record_size):
    """Reuse exact corrected providers from the same qualified source reference."""
    manifest_raw = (release/'manifest.json').read_bytes(); manifest = json.loads(manifest_raw)
    report = json.loads(release_artifact(release,manifest,report_name).read_text())
    if (report.get('new-module-admission') is not False or report['configuration-sha256'] != config_sha
            or report['source-reference-manifest-sha256'] != source_manifest_sha
            or len(set(names)) != len(names)):
        raise ValueError('candidate providers must share the qualified source/configuration')
    exports = {}; inventory = {}; existing = {line.split('\t')[1] for line in rows.splitlines()}
    for name in names:
        if not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*',name): raise ValueError('invalid provider module name')
        raw = release_artifact(release,manifest,name+'.ko').read_bytes()
        _,_,meta = CORE['ELF']['unversioned_module'](raw); sections = CORE['ELF']['sections'](raw)
        if (report['modules'][name]['sha256'] != sha(raw) or meta['name'] != [name]
                or meta['vermagic'] != magic or len(sections['.gnu.linkonce.this_module']) != record_size):
            raise ValueError('candidate provider identity/metadata differs')
        provided = CORE['EXPORTS']['exports'](raw) if any(sections.get(n) for n in ['__ksymtab','__ksymtab_gpl']) else {}
        if set(provided)&existing: raise ValueError('candidate provider competes with an existing API owner')
        existing.update(provided); exports[name] = provided
        inventory[name] = {'sha256':sha(raw),'exports':len(provided),'depends':meta.get('depends',[])}
    return rows+symbol_rows({},exports), {'build-id':manifest['build_id'],'manifest-sha256':sha(manifest_raw),
        'source-report-sha256':manifest['artifacts'][report_name],'modules':inventory}


def build(a):
    k = a.source.resolve(); out = a.out.resolve(); out.mkdir(parents=True, exist_ok=False)
    manifest = json.loads((a.reference/'manifest.json').read_text())
    report_path = release_artifact(a.reference, manifest, a.report)
    report = json.loads(report_path.read_text())
    config_path = release_artifact(a.reference, manifest, a.config)
    if (report['new-module-admission'] is not False or report['kernel-image-sha256'] != sha(a.image.read_bytes())
            or report['configuration-sha256'] != sha(config_path.read_bytes())):
        raise ValueError('matching source compiler report and configuration required')
    profile = report['profiles'][a.profile]
    objects = {Path(name).name: pin for name, pin in profile['objects'].items()}
    provider_names = getattr(a,'provider_module',None) or []
    if bool(getattr(a,'provider_reference',None)) != bool(provider_names) or (provider_names and not a.provider_report):
        raise ValueError('provider release, report and module selections required together')
    if getattr(a,'all_modules',False): a.module = sorted(set(objects)-set(provider_names))
    if not a.module or set(a.module)&set(provider_names): raise ValueError('selected modules must not replace providers')
    if len(objects) != len(profile['objects']) or len(set(a.module)) != len(a.module):
        raise ValueError('unambiguous selected source module names required')
    for name in a.module:
        if not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*', name) or name not in objects:
            raise ValueError('selected module absent from compiler reference')
    rows, magic, record_size = provider_metadata(a.image.read_bytes(), a.providers)
    provider_evidence = None
    if provider_names:
        rows,provider_evidence = candidate_providers(rows,a.provider_reference,provider_names,a.provider_report,
            sha((a.reference/'manifest.json').read_bytes()),report['configuration-sha256'],magic,record_size)
    (k/'.config').write_bytes(config_path.read_bytes())
    make = ['make', '-C', str(k), 'ARCH=arm64', 'HOSTCC=cc', 'CC=cc', 'LD=ld']
    CORE['run'](make+['olddefconfig', 'modules_prepare'], out/'prepare.log')
    if sha((k/'.config').read_bytes()) != report['configuration-sha256']:
        raise ValueError('prepared module configuration differs from qualified source objects')
    (k/'Module.symvers').write_text(rows)
    module_dir = out/'modules'; module_dir.mkdir()
    makefile = ['obj-m := '+' '.join(n+'.o' for n in a.module)]
    source_hashes = {}
    for name in a.module:
        path = release_artifact(a.reference, manifest, a.object_prefix+name+'.reference.o')
        if sha(path.read_bytes()) != objects[name]['sha256']: raise ValueError('compiler source object differs')
        payload = module_dir/(name+'_payload.o'); shutil.copyfile(path, payload)
        source_hashes[name] = sha(payload.read_bytes())
        makefile.append(name+'-y := '+name+'_payload.o')
    (module_dir/'Makefile').write_text('\n'.join(makefile)+'\n')
    # The qualified reference objects already passed the ARM64 layout script.
    # Apply the common export script at final link, without creating a second
    # copy of ARM64's BYTE(0) PLT placeholders. Kbuild/modpost stay unmodified.
    CORE['run'](make+['-j'+str(a.jobs), 'M='+str(module_dir),
                     'KBUILD_LDS_MODULE='+str(k/'scripts/module-common.lds'), 'modules'], out/'modules.log')
    log = (out/'modules.log').read_text()
    if re.search(r'\b(?:WARNING|ERROR):|: (?:warning|error|fatal error):', log):
        raise ValueError('standard Kbuild module diagnostics; preserve log')
    results = {}
    for name in a.module:
        raw = (module_dir/(name+'.ko')).read_bytes()
        strong, weak, meta = CORE['ELF']['unversioned_module'](raw)
        sections = CORE['ELF']['sections'](raw)
        if (meta['name'] != [name] or meta['vermagic'] != magic or
                len(sections['.gnu.linkonce.this_module']) != record_size or '__this_module' in strong|weak):
            raise ValueError('Kbuild-produced module identity/record differs from retained provider metadata')
        if sha((module_dir/(name+'_payload.o')).read_bytes()) != source_hashes[name]:
            raise ValueError('qualified source object changed during module assembly')
        results[name] = {'sha256': sha(raw), 'qualified-source-object-sha256': source_hashes[name],
                         'vermagic': magic[0], 'module-record-bytes': record_size,
                         'depends': meta.get('depends', []), 'license': meta.get('license', []),
                         'strong-imports': len(strong), 'weak-imports': len(weak)}
    if (k/'arch/arm64/boot/Image').exists(): raise ValueError('unexpected replacement kernel')
    result = {'version': 1, 'scope': 'Standard native Kbuild assembly of selected qualified source objects only',
              'source-build-id': manifest['build_id'], 'source-manifest-sha256': sha((a.reference/'manifest.json').read_bytes()),
              'source-report-sha256': sha(report_path.read_bytes()), 'profile': a.profile,
              'configuration-sha256': report['configuration-sha256'], 'modules': results,
              'recompiled-packet-source-objects': 0, 'module-envelope-producer': 'unmodified upstream Kbuild/modpost',
              'export-licensing-and-namespace-source': 'exact native search/relocation witnesses and pinned stock module exports',
              'symbol-CRC-validations': 0, 'MODVERSIONS': 'n', 'new-module-admission': False,
              'whole-loader-ABI-qualified': False, 'full-fw4-qualified': False, 'hardware-accessed': False}
    if provider_evidence: result['reused-candidate-providers'] = provider_evidence
    (out/'module-assembly.json').write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ['source', 'reference', 'image', 'providers', 'out']: p.add_argument('--'+name, type=Path, required=True)
    for name in ['report', 'config', 'profile', 'object-prefix']: p.add_argument('--'+name, required=True)
    selection = p.add_mutually_exclusive_group(required=True)
    selection.add_argument('--module', action='append'); selection.add_argument('--all-modules',action='store_true')
    p.add_argument('--provider-reference',type=Path); p.add_argument('--provider-report')
    p.add_argument('--provider-module',action='append'); p.add_argument('--jobs', type=int, default=2)
    a = p.parse_args()
    if not 1 <= a.jobs <= 3: raise ValueError('bounded native compilation jobs required')
    build(a)
