#!/usr/bin/env python3
"""Recompose all firewall objects, then compile the actual FIB inline witness."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import struct
from types import SimpleNamespace

BASE = Path(__file__).resolve().parent
PACKET = runpy.run_path(str(BASE/'compile.py'))
CORE = PACKET['CORE']
FIREWALL = runpy.run_path(str(BASE.parent/'compile-firewall.py'))
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def main(a):
    out = a.out.resolve(); out.mkdir(parents=True, exist_ok=False)
    lock = json.loads((BASE/'fib-device-source.lock.json').read_text())
    prepared = json.loads(a.prepared.read_text())
    header = a.source/'include/net/netfilter/nft_fib.h'
    view = a.source/'include/net/netfilter/device_view54.h'
    if (sha(header.read_bytes()) != lock['source-after-sha256'] or
            sha(view.read_bytes()) != lock['device-view-sha256'] or
            prepared['source-after-sha256'] != lock['source-after-sha256']):
        raise ValueError('matching strictly prepared FIB source required')
    complete = out/'complete-firewall'
    FIREWALL['compile_firewall'](SimpleNamespace(source=a.source, out=complete, image=a.image,
                                               providers=a.providers, route_reference=a.route_reference, jobs=a.jobs))
    firewall = json.loads((complete/'legacy-nft-firewall-compiler.json').read_text())
    if any(p['unclosed-imports'] for p in firewall['profiles'].values()):
        raise ValueError('corrected complete firewall source imports unclosed')
    objects = []
    configurations = {}
    for profile, flags in [('retained', ['SC_NFT_STOCK_54_REFERENCE', 'SC_NFT_UKL_54_OFFLINE']),
                           ('native', ['SC_NFT_NATIVE_REFERENCE',
                                       'sc_fib_loopback54=sc_fib_native_loopback54',
                                       'sc_fib_constants=sc_fib_native_constants'])]:
        leaf = out/(profile+'-probe'); leaf.mkdir()
        shutil.copyfile(BASE/'fib-probe.c', leaf/'fib_probe.c')
        (leaf/'Makefile').write_text('obj-m := fib_probe.o\n')
        log = out/(profile+'-probe.log')
        CORE['run'](['make', '-C', str(a.source.resolve()), 'ARCH=arm64', 'HOSTCC=cc', 'CC=cc', 'LD=ld',
                     'M='+str(leaf), 'KCFLAGS='+' '.join('-D'+f for f in flags), 'fib_probe.o'], log)
        if any(x in log.read_text() for x in [': warning:', ': error:', ': fatal error:']):
            raise ValueError('actual FIB consumer probe compiler diagnostics')
        raw = (leaf/'fib_probe.o').read_bytes()
        if CORE['imports'](raw): raise ValueError('unexpected actual FIB probe import')
        fields = struct.unpack('<3Q', CORE['ELF']['sections'](raw)['.sc_fib_constants'])
        configurations[profile] = {'source-object-sha256': sha(raw), 'native-header-flags-offset': fields[0],
                                   'IFF_LOOPBACK': fields[1], 'PACKET_HOST': fields[2]}
        objects.append(leaf/'fib_probe.o')
        (out/(profile+'-fib-probe.o')).write_bytes(raw)
    fields = configurations['native']
    if fields['native-header-flags-offset'] == 536 or fields['PACKET_HOST'] != 0:
        raise ValueError('expected explicit retained/native mismatch fixture')
    (out/'fib-constants.h').write_text('#define SC_NATIVE_FLAGS '+str(fields['native-header-flags-offset'])+
                                     '\n#define SC_LOOPBACK '+str(fields['IFF_LOOPBACK'])+
                                     '\n#define SC_HOST_PACKET '+str(fields['PACKET_HOST'])+'\n')
    image = a.image.read_bytes(); _, symbols, _ = PACKET['SYMBOLS']['inspect'](image)
    helpers = ['dev_get_flags', 'memset', 'memcpy']
    provides = '\n'.join(n+' = '+hex(0x41000000+symbols[n])+';' for n in helpers)
    (out/'kernel.S').write_text('.section .retained,"ax"\n.incbin "'+str(a.image.resolve())+'"\n')
    (out/'fixture.lds').write_text('''ENTRY(_start)
PHDRS {text PT_LOAD FLAGS(5);data PT_LOAD FLAGS(6);retained PT_LOAD FLAGS(5);}
SECTIONS { . = 0x40080000; .text : { *(.text.start) *(.text*) } :text
 .rodata : { *(.rodata*) } :text
 . = ALIGN(4096); .data : { *(.data*) } :data .bss : { *(.bss*) *(COMMON) } :data
 . = 0x41000000; .retained : { *(.retained) } :retained
 /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.sc_fib_constants) } }
'''+provides+'\n')
    CORE['run'](['cc', '-O2', '-Wall', '-Wextra', '-Werror', '-nostdlib', '-static',
                 '-fno-pie', '-no-pie', '-ffreestanding', '-fno-builtin', '-fno-strict-aliasing',
                 '-fno-stack-protector', '-mgeneral-regs-only', '-I', str(out), '-Wl,--build-id=none',
                 '-Wl,-T,'+str(out/'fixture.lds'), str(BASE/'fixture-start.S'), str(BASE/'fib-fixture.c'),
                 *map(str, objects), str(out/'kernel.S'), '-o', str(out/'fib-fixture.elf')], out/'fixture-link.log')
    elf = (out/'fib-fixture.elf').read_bytes()
    PACKET['verify_payloads'](elf, image, {})
    result = {'version': 1, 'reference-id': 'mc7510-stock54-nft-fib-device-source.1',
              'scope': 'Strict one-consumer FIB device flags correction and complete twenty-object source recomposition',
              'kernel-image-sha256': sha(image), 'source-preparation': prepared,
              'complete-firewall-reference-sha256': sha((complete/'legacy-nft-firewall-compiler.json').read_bytes()),
              'source-object-count-per-profile': firewall['source-object-count-per-profile'],
              'compiler-warning-count': 0, 'unclosed-imports': [], 'probe-profiles': configurations,
              'fixture-elf-sha256': sha(elf), 'kernel-instructions-byte-identical': True,
              'helper-offsets': {n: symbols[n] for n in helpers},
              'source-sha256': {n: sha((BASE/n).read_bytes()) for n in ['fib-probe.c', 'fib-fixture.c', 'fib-device-source.lock.json', 'fixture-start.S']},
              'fixture-executed': False, 'Linux-booted': False, 'module-entry-called': False,
              'individual-packet-type-bits-qualified': False, 'whole-shared-structures-qualified': False,
              'new-module-admission': False, 'full-fw4-qualified': False, 'hardware-accessed': False}
    (out/'legacy-fib-device-compiler.json').write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['source', 'image', 'providers', 'route-reference', 'prepared', 'out']:
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--jobs', type=int, default=2)
    args = parser.parse_args()
    if not 1 <= args.jobs <= 3: raise ValueError('bounded native jobs required')
    main(args)
