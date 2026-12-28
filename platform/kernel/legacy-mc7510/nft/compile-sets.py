#!/usr/bin/env python3
"""Compile sealed bounded set backports on stock-kernel reference source only."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import struct

BASE = Path(__file__).resolve().parent
CORE = runpy.run_path(str(BASE/'compile-reference.py'))
SETS = runpy.run_path(str(BASE/'prepare-sets.py'))
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def compile_sets(a):
    k = a.source.resolve(); out = a.out.resolve(); out.mkdir(parents=True, exist_ok=False)
    lock = json.loads((BASE/'sets-source.lock.json').read_text())
    receipt = SETS['prepare'](k, a.patches.resolve(), lock)
    (out/'set-source.json').write_text(json.dumps(receipt, indent=2)+'\n')
    config = [str(k/'scripts/config'), '--file', str(k/'.config'), '-m', 'NF_TABLES_SET']
    CORE['run'](config, out/'set-select.log')
    make = ['make', '-C', str(k), 'ARCH=arm64', 'HOSTCC=cc', 'CC=cc', 'LD=ld']
    CORE['run'](make+['olddefconfig', 'prepare'], out/'set-prepare.log')
    cfg = (k/'.config').read_bytes()
    if b'CONFIG_NF_TABLES_SET=m\n' not in cfg or b'CONFIG_NF_TABLES=m\n' not in cfg:
        raise ValueError('complete core/set Kbuild selection required')
    (out/'set-reference.config').write_bytes(cfg)
    provider = a.provider.read_bytes()
    if sha(provider) != json.loads((BASE.parent/'nft-reference.lock.json').read_text())['provider']['sha256']:
        raise ValueError('retained nfnetlink provider differs')
    stock = CORE['EXPORTS']['exports'](provider)
    baseline = json.loads(a.core_reference.read_text())
    if baseline['kernel-image-sha256'] != sha(a.image.read_bytes()) or baseline['new-module-admission'] is not False:
        raise ValueError('wrong namespace compiler reference')
    profiles = {}
    for profile, flag in [('retained', 'SC_NFT_STOCK_54_REFERENCE'), ('native', 'SC_NFT_NATIVE_REFERENCE')]:
        log = out/(profile+'-sets.log')
        CORE['run'](make+['-j'+str(a.jobs), 'KCFLAGS=-D'+flag,
                         'net/netfilter/nf_tables.o', 'net/netfilter/nf_tables_set.o'], log)
        if any(w in log.read_text() for w in [': warning:', ': error:', ': fatal error:']):
            raise ValueError('set backport compiler diagnostic')
        core = out/(profile+'-nf_tables.reference.o')
        CORE['run'](['ld', '-r', '-T', 'scripts/module-common.lds', '-T', 'arch/arm64/kernel/module.lds',
                     'net/netfilter/nf_tables.o', '-o', str(core)], out/(profile+'-set-link.log'), cwd=k)
        exports = CORE['EXPORTS']['exports'](core.read_bytes())
        if len(exports) != baseline['core-native-exports']:
            raise ValueError('bounded set stage changed core export count')
        objects = {'core': core, 'set-provider': k/'net/netfilter/nf_tables_set.o'}
        shutil.copyfile(objects['set-provider'], out/(profile+'-nf_tables_set.reference.o'))
        requests = sorted({n for p in objects.values() for n in CORE['imports'](p.read_bytes())})
        kernel = CORE['KERNEL']['inspect'](a.image.read_bytes(), requests)['selected-api']
        resolution = {n: ('retained-kernel' if kernel[n]['status'] == 'native-export-observed' else
                          'stock-nfnetlink' if n in stock else 'private-nft-core' if n in exports else
                          'module-envelope' if n == '__this_module' else 'not-observed') for n in requests}
        probe = out/(profile+'-probe'); probe.mkdir()
        shutil.copyfile(BASE/'namespace-probe.c', probe/'sc_nft_probe.c')
        (probe/'Makefile').write_text('obj-m := sc_nft_probe.o\n')
        CORE['run'](make+['M='+str(probe), 'KCFLAGS=-D'+flag, 'sc_nft_probe.o'], out/(profile+'-set-probe.log'))
        raw = (probe/'sc_nft_probe.o').read_bytes(); sections = CORE['ELF']['sections'](raw)
        layout = struct.unpack('<7Q', sections['.sc_nft_layout'])
        if layout[:6] != (104, 64, 16, 32, 48, 56):
            raise ValueError('private namespace/set-update or pernet descriptor layout differs')
        (out/(profile+'-set-probe.o')).write_bytes(raw)
        profiles[profile] = {'core-sha256': sha(core.read_bytes()), 'core-exports': len(exports),
                             'set-provider-sha256': sha(objects['set-provider'].read_bytes()),
                             'source-provider-object-sha256': sha((k/'net/netfilter/nft_set_pipapo.o').read_bytes()),
                             'private-state-bytes': layout[0], 'pernet-descriptor-bytes': layout[1],
                             'import-providers': resolution,
                             'unclosed-imports': [n for n in resolution if resolution[n] == 'not-observed']}
    if (k/'arch/arm64/boot/Image').exists(): raise ValueError('unexpected replacement Image')
    result = {'version': 1, 'scope': 'Bounded concatenated interval membership and clone finalization compiler reference',
              'source-lock-sha256': sha((BASE/'sets-source.lock.json').read_bytes()),
              'namespace-compiler-reference-sha256': sha(a.core_reference.read_bytes()),
              'kernel-image-sha256': sha(a.image.read_bytes()), 'profiles': profiles,
              'config-sha256': sha(cfg), 'compiler-warning-count': 0,
              'source-policy': 'No concatenated timeout/map/object/dynamic set admission; scalar interval membership only',
              'module-envelope-produced': False, 'new-module-admission': False, 'full-fw4-qualified': False,
              'kernel-Image-built': False, 'hardware-accessed': False, 'deployment-authorised': False,
              'limits': ['Compiler/layout evidence is not Linux RCU, allocation-failure or packet qualification',
                         'Compose later type/owner/route/packet stages before a new target candidate',
                         'Actual generated fw4 rules and separately authorised runtime qualification remain required']}
    (out/'legacy-nft-set-compiler.json').write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for n in ['source', 'out', 'patches', 'provider', 'image', 'core-reference']:
        p.add_argument('--'+n, type=Path, required=True)
    p.add_argument('--jobs', type=int, default=2); a = p.parse_args()
    if not 1 <= a.jobs <= 3: raise ValueError('bounded compiler parallelism required')
    compile_sets(a)
