#!/usr/bin/env python3
"""Compile the retained-kernel firewall reference; never manufacture target metadata."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import struct

BASE = Path(__file__).resolve().parent
CORE = runpy.run_path(str(BASE/'compile-reference.py'))
STOCK = runpy.run_path(str(BASE.parent/'tools/inspect-stock-providers.py'))
NAT = runpy.run_path(str(BASE/'nat/check-bridge.py'))
sha = lambda b: hashlib.sha256(b).hexdigest()
MODULES = ['NF_TABLES', 'NF_TABLES_SET', 'NFT_CT', 'NFT_COUNTER', 'NFT_OBJREF', 'NFT_NAT',
           'NFT_MASQ', 'NFT_REDIR', 'NFT_LOG', 'NFT_LIMIT', 'NFT_REJECT', 'NFT_REJECT_INET',
           'NFT_REJECT_IPV4', 'NFT_REJECT_IPV6', 'NFT_FIB', 'NFT_FIB_INET', 'NFT_FIB_IPV4', 'NFT_FIB_IPV6']
TARGETS = ['net/netfilter/'+n+'.o' for n in ['nf_tables', 'nf_tables_set', 'nft_ct', 'nft_chain_nat',
           'nft_nat', 'nft_masq', 'nft_redir', 'nft_limit', 'nft_log', 'nft_counter', 'nft_objref',
           'nft_reject', 'nft_reject_inet', 'nft_fib', 'nft_fib_inet']]
TARGETS += ['net/'+family+'/netfilter/'+name+'_'+family+'.o'
            for family in ['ipv4', 'ipv6'] for name in ['nft_fib', 'nft_reject']]


def compile_firewall(a):
    k = a.source.resolve(); out = a.out.resolve(); out.mkdir(parents=True, exist_ok=False)
    route = json.loads(a.route_reference.read_text())
    if (route['reference-id'] != 'mc7510-stock54-nft-routing-source.1' or route['new-module-admission'] is not False
            or route['kernel-image-sha256'] != sha(a.image.read_bytes())):
        raise ValueError('matching source/route reference required')
    stock = STOCK['inspect'](a.image.read_bytes(), a.providers.resolve())
    (out/'stock-provider-reference.json').write_text(json.dumps(stock, indent=2)+'\n')
    bridge = NAT['check'](False)
    (out/'nat-bridge-regression.json').write_text(json.dumps(bridge, indent=2)+'\n')
    before = (k/'.config').read_bytes()
    command = [str(k/'scripts/config'), '--file', str(k/'.config')]
    for name in MODULES: command += ['-m', name]
    CORE['run'](command, out/'firewall-select.log')
    make = ['make', '-C', str(k), 'ARCH=arm64', 'HOSTCC=cc', 'CC=cc', 'LD=ld']
    CORE['run'](make+['olddefconfig', 'prepare'], out/'firewall-prepare.log')
    config = (k/'.config').read_bytes()
    if any(('CONFIG_'+name+'=m\n').encode() not in config for name in MODULES):
        raise ValueError('complete native expression selection required')
    (out/'firewall-reference.config').write_bytes(config)
    references = json.loads((BASE/'packet-layout-reference-v1.json').read_text())
    profiles = {}
    for profile, flags in [('retained', ['SC_NFT_STOCK_54_REFERENCE', 'SC_NFT_UKL_54_OFFLINE']),
                           ('native', ['SC_NFT_NATIVE_REFERENCE'])]:
        options = 'KCFLAGS='+' '.join('-D'+f for f in flags)
        log = out/(profile+'-firewall-compile.log')
        CORE['run'](make+['-j'+str(a.jobs), options, *TARGETS], log)
        if any(x in log.read_text() for x in [': warning:', ': error:', ': fatal error:']):
            raise ValueError('complete firewall reference compiler diagnostics')
        leaf = out/(profile+'-nat'); leaf.mkdir()
        for name in ['nat_bridge.c', 'nat_bridge.h', 'nat_binding54.c', 'packet_reference.c']:
            shutil.copyfile(BASE/'nat'/name, leaf/name)
        (leaf/'Makefile').write_text('obj-m := sc_nat_bridge54.o packet_reference.o\nsc_nat_bridge54-y := nat_bridge.o nat_binding54.o\n')
        natlog = out/(profile+'-nat-binding.log')
        CORE['run'](make+['M='+str(leaf), options+' -DSC_NAT_REFERENCE_LINUX', 'sc_nat_bridge54.o', 'packet_reference.o'], natlog)
        if any(x in natlog.read_text() for x in [': warning:', ': error:', ': fatal error:']):
            raise ValueError('NAT binding/layout reference compiler diagnostics')
        candidates = {str(Path(n).with_suffix('')): k/n for n in TARGETS}
        candidates['sc_nat_bridge54'] = leaf/'sc_nat_bridge54.o'
        objects, exports, imports = {}, {}, {}
        for name, path in candidates.items():
            label = Path(name).name
            dst = out/(profile+'-'+label+'.reference.o')
            CORE['run'](['ld', '-r', '-T', 'scripts/module-common.lds', '-T', 'arch/arm64/kernel/module.lds',
                         str(path), '-o', str(dst)], out/(profile+'-'+label+'-link.log'), cwd=k)
            raw = dst.read_bytes(); sections = CORE['ELF']['sections'](raw)
            provided = CORE['EXPORTS']['exports'](raw) if any(sections.get(n) for n in ['__ksymtab', '__ksymtab_gpl']) else {}
            for symbol in provided:
                if symbol in exports or symbol in stock['exports']:
                    raise ValueError('competing candidate/stock API owner: '+symbol)
                exports[symbol] = label
            imports[label] = CORE['imports'](raw)
            objects[label] = {'sha256': sha(raw), 'native-exports': sorted(provided)}
        requests = sorted({n for values in imports.values() for n in values})
        kernel = CORE['KERNEL']['inspect'](a.image.read_bytes(), sorted(set(requests)|set(exports)))['selected-api']
        if any(kernel[n]['status'] == 'native-export-observed' for n in exports):
            raise ValueError('candidate duplicates a native retained-kernel export')
        resolution = {n: ('retained-kernel' if kernel[n]['status'] == 'native-export-observed' else
                          'stock-'+stock['exports'][n] if n in stock['exports'] else
                          'candidate-'+exports[n] if n in exports else
                          'module-envelope' if n == '__this_module' else 'not-observed') for n in requests}
        layout_raw = (leaf/'packet_reference.o').read_bytes()
        (out/(profile+'-packet-layout.o')).write_bytes(layout_raw)
        blob = CORE['ELF']['sections'](layout_raw)['.sc_packet_layout']
        if len(blob) != len(references['field-order'])*8: raise ValueError('typed layout probe field inventory differs')
        values = dict(zip(references['field-order'], struct.unpack('<'+'Q'*(len(blob)//8), blob)))
        differences = {n: {'historical-retained': expected, 'new-native-reference': values[n]}
                       for n, expected in references['historical-retained-field-offsets'].items() if values[n] != expected}
        profiles[profile] = {'objects': objects, 'imports': imports, 'providers': resolution,
                             'unclosed-imports': [n for n in resolution if resolution[n] == 'not-observed'],
                             'typed-header-layout': values, 'historical-field-differences': differences,
                             'whole-target-layout-qualified': False}
    if (k/'arch/arm64/boot/Image').exists(): raise ValueError('unexpected replacement Image')
    result = {'version': 1, 'reference-id': 'mc7510-stock54-nft-firewall-source.1',
              'scope': 'Complete native expression/NAT source compiler and typed-header reference only',
              'kernel-image-sha256': sha(a.image.read_bytes()), 'stock-provider-reference': stock['reference-id'],
              'source-route-reference-sha256': sha(a.route_reference.read_bytes()),
              'configuration-before-sha256': sha(before), 'configuration-sha256': sha(config),
              'new-config-selections': MODULES, 'profiles': profiles, 'source-object-count-per-profile': len(TARGETS)+1,
              'compiler-warning-count': 0, 'NAT-bridge-source-controls': 6,
              'manually-constructed-module-envelope': False, 'module-envelope-produced': False,
              'stock-dependencies-replaced': False, 'kernel-replacement': False,
              'packet-NAT-qualified': False, 'full-fw4-qualified': False, 'new-module-admission': False,
              'hardware-accessed': False, 'deployment-authorised': False,
              'remaining': ['Unwitnessed active packet/trace/helper/IPv6/ECMP and whole structure ABI',
                            'Real Linux locking/RCU and vendor flow invalidation/reinjection',
                            'Actual generated fw4 rules and positive per-module envelope/loader/runtime qualification']}
    (out/'legacy-nft-firewall-compiler.json').write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ['source', 'out', 'image', 'providers', 'route-reference']: p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--jobs', type=int, default=2); a = p.parse_args()
    if not 1 <= a.jobs <= 3: raise ValueError('bounded native compiler jobs required')
    compile_firewall(a)
