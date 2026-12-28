#!/usr/bin/env python3
"""Compile real route expressions with an explicit exported IPv4 boundary."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import shutil

BASE = Path(__file__).resolve().parent
CORE = runpy.run_path(str(BASE/'compile-reference.py'))
ROUTE = runpy.run_path(str(BASE/'prepare-route.py'))
sha = lambda b: hashlib.sha256(b).hexdigest()
TARGETS = {'core': 'net/netfilter/nf_tables.o', 'sets': 'net/netfilter/nf_tables_set.o',
           'fib': 'net/netfilter/nft_fib.o', 'fib-inet': 'net/netfilter/nft_fib_inet.o',
           'fib-ipv4': 'net/ipv4/netfilter/nft_fib_ipv4.o',
           'fib-ipv6': 'net/ipv6/netfilter/nft_fib_ipv6.o'}


def compile_route(a):
    k = a.source.resolve(); out = a.out.resolve(); out.mkdir(parents=True, exist_ok=False)
    composed = json.loads(a.composed.read_text())
    if (composed['reference-id'] != 'mc7510-stock54-nft-source.1' or composed['new-module-admission'] is not False
            or composed['private-state-bytes'] != 104 or composed['kernel-image-sha256'] != sha(a.image.read_bytes())):
        raise ValueError('qualified composed source reference required')
    lock = json.loads((BASE/'route-source.lock.json').read_text())
    prepared = ROUTE['prepare'](k, lock)
    (out/'route-source.json').write_text(json.dumps(prepared, indent=2)+'\n')
    before = (k/'.config').read_bytes()
    select = [str(k/'scripts/config'), '--file', str(k/'.config')]
    choices = ['NFT_FIB', 'NFT_FIB_IPV4', 'NFT_FIB_IPV6', 'NFT_FIB_INET']
    for name in choices: select += ['-m', name]
    CORE['run'](select, out/'route-select.log')
    make = ['make', '-C', str(k), 'ARCH=arm64', 'HOSTCC=cc', 'CC=cc', 'LD=ld']
    CORE['run'](make+['olddefconfig', 'prepare'], out/'route-prepare.log')
    config = (k/'.config').read_bytes()
    if any(('CONFIG_'+n+'=m\n').encode() not in config for n in choices):
        raise ValueError('matching routing modules not selected')
    if any((line+'\n').encode() not in config for line in lock['required-config']):
        raise ValueError('retained policy-routing configuration required')
    (out/'route-reference.config').write_bytes(config)
    nfnl = a.provider.read_bytes()
    if sha(nfnl) != json.loads((BASE.parent/'nft-reference.lock.json').read_text())['provider']['sha256']:
        raise ValueError('wrong stock nfnetlink provider')
    stock = CORE['EXPORTS']['exports'](nfnl)
    profiles = {}
    for name, flags in [('retained', ['SC_NFT_STOCK_54_REFERENCE', 'SC_NFT_UKL_54_OFFLINE']),
                         ('native', ['SC_NFT_NATIVE_REFERENCE'])]:
        log = out/(name+'-route-compile.log')
        CORE['run'](make+['-j'+str(a.jobs), 'KCFLAGS='+' '.join('-D'+x for x in flags), *TARGETS.values()], log)
        if any(x in log.read_text() for x in [': warning:', ': error:', ': fatal error:']):
            raise ValueError('routing reference compiler diagnostics')
        objects, exports, import_names = {}, {}, {}
        for label, target in TARGETS.items():
            path = out/(name+'-'+label+'.reference.o')
            CORE['run'](['ld', '-r', '-T', 'scripts/module-common.lds', '-T', 'arch/arm64/kernel/module.lds',
                         target, '-o', str(path)], out/(name+'-'+label+'-link.log'), cwd=k)
            raw = path.read_bytes(); sections = CORE['ELF']['sections'](raw)
            exported = CORE['EXPORTS']['exports'](raw) if any(sections.get(s) for s in ['__ksymtab', '__ksymtab_gpl']) else {}
            for symbol in exported:
                if symbol in exports: raise ValueError('conflicting candidate routing providers')
                exports[symbol] = label
            objects[label] = {'sha256': sha(raw), 'exports': sorted(exported)}
            import_names[label] = CORE['imports'](raw)
        requests = sorted({n for values in import_names.values() for n in values})
        kernel = CORE['KERNEL']['inspect'](a.image.read_bytes(), requests)['selected-api']
        if ('__fib_lookup' not in import_names['fib-ipv4']
                or kernel['__fib_lookup']['status'] != 'native-export-observed'):
            raise ValueError('IPv4 expression must use the positive stock exported rules entrypoint')
        owners = {n: ('retained-kernel' if kernel[n]['status'] == 'native-export-observed' else
                      'stock-nfnetlink' if n in stock else 'candidate-'+exports[n] if n in exports else
                      'module-envelope' if n == '__this_module' else 'not-observed') for n in requests}
        profiles[name] = {'objects': objects, 'imports': import_names, 'providers': owners,
                          'unclosed-imports': [n for n in owners if owners[n] == 'not-observed']}
    if (k/'arch/arm64/boot/Image').exists(): raise ValueError('unexpected replacement Image')
    result = {'version': 1, 'reference-id': 'mc7510-stock54-nft-routing-source.1',
              'scope': 'Matching native core/set/family source compiler reference; IPv4 private namespace access removed',
              'composed-source-receipt-sha256': sha(a.composed.read_bytes()),
              'route-source-lock-sha256': sha((BASE/'route-source.lock.json').read_bytes()),
              'kernel-image-sha256': sha(a.image.read_bytes()),
              'configuration-before-sha256': sha(before), 'configuration-sha256': sha(config),
              'new-config-selections': choices, 'profiles': profiles, 'compiler-warning-count': 0,
              'IPv4-entrypoint': '__fib_lookup with original flags OR FIB_LOOKUP_NOREF; caller RCU obligation',
              'IPv6-source': 'Unmodified upstream compiler reference; no new IPv6 ABI qualification',
              'flow-result-and-next-hop-layout-qualified': False, 'packet-path-qualified': False,
              'firmware-assembly-admitted': False, 'new-module-admission': False,
              'module-envelope-produced': False, 'full-fw4-qualified': False,
              'kernel-replacement': False, 'hardware-accessed': False, 'deployment-authorised': False}
    (out/'legacy-nft-route-compiler.json').write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for n in ['source', 'out', 'image', 'provider', 'composed']: p.add_argument('--'+n, type=Path, required=True)
    p.add_argument('--jobs', type=int, default=2); a = p.parse_args()
    if not 1 <= a.jobs <= 3: raise ValueError('bounded native compiler jobs required')
    compile_route(a)
