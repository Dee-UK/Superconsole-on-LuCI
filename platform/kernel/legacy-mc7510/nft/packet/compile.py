#!/usr/bin/env python3
"""Build a bounded retained-instruction witness, not a Linux boot or module."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import struct

BASE = Path(__file__).resolve().parent
CORE = runpy.run_path(str(BASE.parent/'compile-reference.py'))
SYMBOLS = runpy.run_path(str(BASE.parents[1]/'tools/retained-symbols.py'))
sha = lambda raw: hashlib.sha256(raw).hexdigest()
HELPERS = ['dev_getbyhwaddr_rcu', 'ccmni_change_mtu', '__copy_skb_header',
           'skb_scrub_packet', 'memcpy', 'memset', 'memcmp']
FIELDS = ['net.dev_base_head', 'device.dev_list', 'device.type', 'device.addr_len',
          'device.dev_addr', 'device.mtu', 'skb.dev', 'skb.tstamp', 'skb.priority',
          'skb.skb_iif', 'skb.mark', 'skb.protocol']
RETAINED = dict(zip(FIELDS, [144, 80, 564, 607, 792, 552, 16, 32, 140, 144, 164, 176]))
BITS = ['packet_flags', 'forwarding_marks', 'nf_trace', 'pkt_type', 'ignore_df']


def fixture_sections(raw):
    if (len(raw) < 64 or raw[:7] != b'\x7fELF\x02\x01\x01' or
            struct.unpack_from('<HH', raw, 16) != (2, 183) or
            struct.unpack_from('<Q', raw, 24)[0] != 0x40080000):
        raise ValueError('bounded ARM64 executable fixture required')
    phoff, shoff = struct.unpack_from('<QQ', raw, 32)
    phsize, phcount, shsize, shcount, names = struct.unpack_from('<HHHHH', raw, 54)
    if (phsize != 56 or not 1 <= phcount <= 8 or phoff+phsize*phcount > len(raw) or
            shsize != 64 or not shcount or names >= shcount or shoff+shsize*shcount > len(raw)):
        raise ValueError('invalid fixture ELF tables')
    programs = [struct.unpack_from('<IIQQQQQQ', raw, phoff+i*56) for i in range(phcount)]
    if any(p[0] != 1 or p[3] != p[4] or p[5] > p[6] or p[2]+p[5] > len(raw)
           or p[1] not in [4, 5, 6] or p[3] < 0x40000000 or p[3]+p[6] > 0x48000000 for p in programs):
        raise ValueError('unexpected fixture loader mapping')
    if any(max(a[3], b[3]) < min(a[3]+a[6], b[3]+b[6])
           for i, a in enumerate(programs) for b in programs[i+1:]):
        raise ValueError('overlapping fixture load mappings')
    if not any(p[1] == 5 and p[3] <= 0x40080000 < p[3]+p[5] for p in programs):
        raise ValueError('fixture entry outside executable file payload')
    headers = [struct.unpack_from('<IIQQQQIIQQ', raw, shoff+i*64) for i in range(shcount)]
    def payload(h):
        if h[4]+h[5] > len(raw): raise ValueError('truncated fixture payload')
        return raw[h[4]:h[4]+h[5]]
    if headers[names][1] != 3: raise ValueError('fixture section name table required')
    strings = payload(headers[names]); result = {}
    for h in headers:
        if h[0] >= len(strings) or strings.find(b'\0', h[0]) < 0:
            raise ValueError('invalid fixture section name')
        name = strings[h[0]:strings.index(b'\0', h[0])].decode('ascii')
        if not name: continue
        if name in result: raise ValueError('duplicate fixture section')
        if h[2] & 2 and not any(p[3] <= h[3] and h[3]+h[5] <= p[3]+p[6] and
                                (h[1] == 8 or (h[4]-p[2] == h[3]-p[3] and h[4]+h[5] <= p[2]+p[5]))
                                for p in programs):
            raise ValueError('fixture section is not identically loaded')
        result[name] = (b'' if h[1] == 8 else payload(h), h[3])
    return result


def verify_payloads(elf, kernel, modules):
    sections = fixture_sections(elf)
    if sections.get('.retained') != (kernel, 0x41000000):
        raise ValueError('retained kernel instructions changed')
    addresses = {'xt_mark.ko': 0x40200000, 'xt_CLASSIFY.ko': 0x40201000}
    for name, raw in modules.items():
        text = CORE['ELF']['sections'](raw).get('.text')
        if not text or sections.get('.'+Path(name).stem) != (text, addresses[name]):
            raise ValueError('stock text changed or missing: '+name)


def main(a):
    out = a.out.resolve(); out.mkdir(parents=True, exist_ok=False)
    image = a.image.read_bytes()
    _, symbols, _ = SYMBOLS['inspect'](image)
    lock = json.loads((BASE/'stock-witnesses.lock.json').read_text())
    modules = {n: (a.stock/n).read_bytes() for n in lock['stock-binaries']}
    snippets = []
    for name, raw in modules.items():
        if sha(raw) != lock['stock-binaries'][name]:
            raise ValueError('wrong stock witness: '+name)
        sections = CORE['ELF']['sections'](raw)
        if not sections.get('.text') or sections.get('.rela.text') or sections.get('.rel.text'):
            raise ValueError('only nonempty relocation-free stock text admitted')
        if len(sections['.text']) > 4096 or any(type(n) is not int or n < 0 or n % 4 or n >= len(sections['.text'])
                                               for n in lock['text-symbols'][name].values()):
            raise ValueError('stock witness text/entry bounds differ')
        label = Path(name).stem
        (out/(label+'.text.bin')).write_bytes(sections['.text'])
        snippets.append('.section .'+label+',"ax"\n.incbin "'+str(out/(label+'.text.bin'))+'"\n')
    # All interpolated paths are controlled by the native recipe, not shell input.
    if any(c in str(out)+str(a.image.resolve()) for c in '\n\r"'):
        raise ValueError('unsupported assembler path')
    (out/'stock.S').write_text(''.join(snippets))
    (out/'kernel.S').write_text('.section .retained,"ax"\n.incbin "'+str(a.image.resolve())+'"\n')
    provides = '\n'.join(n+' = '+hex(0x41000000+symbols[n])+';' for n in HELPERS)
    stock_positions = {'xt_mark.ko': 0x40200000, 'xt_CLASSIFY.ko': 0x40201000}
    provides += '\n'+'\n'.join(symbol+' = '+hex(stock_positions[name]+offset)+';'
                               for name, aliases in lock['text-symbols'].items()
                               for symbol, offset in aliases.items())
    (out/'fixture.lds').write_text('''ENTRY(_start)
PHDRS {text PT_LOAD FLAGS(5);data PT_LOAD FLAGS(6);stock PT_LOAD FLAGS(5);retained PT_LOAD FLAGS(5);}
SECTIONS { . = 0x40080000; .text : { *(.text.start) *(.text*) } :text
 .rodata : { *(.rodata*) } :text
 . = ALIGN(4096); .data : { *(.data*) } :data .bss : { *(.bss*) *(COMMON) } :data
 . = 0x40200000; .xt_mark : { *(.xt_mark) } :stock
 . = 0x40201000; .xt_CLASSIFY : { *(.xt_CLASSIFY) } :stock
 . = 0x41000000; .retained : { *(.retained) } :retained
 /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) } }
'''+provides+'\n')
    CORE['run'](['cc', '-O2', '-Wall', '-Wextra', '-Werror', '-nostdlib', '-static',
                 '-fno-pie', '-no-pie', '-ffreestanding', '-fno-builtin', '-fno-strict-aliasing',
                 '-fno-stack-protector', '-mgeneral-regs-only', '-Wl,--build-id=none',
                 '-Wl,-T,'+str(out/'fixture.lds'), str(BASE/'fixture-start.S'), str(BASE/'shared-fields.c'),
                 str(out/'stock.S'), str(out/'kernel.S'), '-o', str(out/'fixture.elf')], out/'fixture-compile.log')
    elf = (out/'fixture.elf').read_bytes()
    verify_payloads(elf, image, modules)
    # Current prepared 5.4 headers/config, not the earlier 6.18 header comparison.
    probe = out/'probe'; probe.mkdir()
    shutil.copyfile(BASE/'shared-reference.c', probe/'shared_reference.c')
    (probe/'Makefile').write_text('obj-m := shared_reference.o\n')
    CORE['run'](['make', '-C', str(a.source.resolve()), 'ARCH=arm64', 'HOSTCC=cc', 'CC=cc', 'LD=ld',
                 'M='+str(probe), 'shared_reference.o'], out/'header-probe.log')
    if any(x in (out/'header-probe.log').read_text() for x in [': warning:', ': error:', ': fatal error:']):
        raise ValueError('typed header probe diagnostics')
    raw = (probe/'shared_reference.o').read_bytes()
    (out/'shared-reference.o').write_bytes(raw)
    sections = CORE['ELF']['sections'](raw)
    blob = sections['.sc_shared_fields']
    if len(blob) != 8*len(FIELDS): raise ValueError('header field inventory differs')
    fields = dict(zip(FIELDS, struct.unpack('<12Q', blob)))
    bits = {n: {str(i): v for i, v in enumerate(sections['.sc_'+n]) if v} for n in BITS}
    result = {'version': 1, 'reference-id': 'mc7510-stock54-shared-fields-compiler.1',
              'scope': 'Offline bounded instruction fixture compiler and typed current5.4 headers only',
              'kernel-image-sha256': sha(image), 'stock-binaries': lock['stock-binaries'],
              'fixture-elf-sha256': sha(elf), 'kernel-image-and-stock-text-byte-identical': True,
              'helper-offsets': {n: symbols[n] for n in HELPERS},
              'header-probe-sha256': sha(raw), 'candidate-configuration-sha256': sha((a.source/'.config').read_bytes()),
              'historical-retained-fields': RETAINED, 'current-header-fields': fields,
              'field-differences': {n: {'historical-retained': v, 'current-header': fields[n]}
                                    for n, v in RETAINED.items() if fields[n] != v},
              'current-header-bit-encodings': bits,
              'source-sha256': {n: sha((BASE/n).read_bytes()) for n in
                                ['shared-fields.c', 'shared-reference.c', 'fixture-start.S', 'stock-witnesses.lock.json']},
              'fixture-executed': False, 'Linux-booted': False, 'module-entry-called': False,
              'whole-shared-structures-qualified': False, 'new-module-admission': False,
              'full-fw4-qualified': False, 'hardware-accessed': False, 'deployment-authorised': False}
    (out/'legacy-shared-fields-compiler.json').write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['image', 'stock', 'source', 'out']: parser.add_argument('--'+name, type=Path, required=True)
    main(parser.parse_args())
