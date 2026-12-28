#!/usr/bin/env python3
"""Host unit fixture for exact retained instructions; never build/load a kernel."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import runpy
import struct
import subprocess

BASE = Path(__file__).resolve().parent
PACKET = runpy.run_path(str(BASE/'compile.py'))
sha = lambda raw: hashlib.sha256(raw).hexdigest()
HELPERS = ['dev_get_iflink', 'dev_get_by_index_rcu', 'nf_hook_slow', 'memcpy', 'memset', 'memcmp']
MARKERS = ['RETAINED_IFINDEX_70_CASES_PASS', 'RETAINED_HOOK_DISPATCH_285_CASES_PASS', 'INDEX_HOOK_ALL_PASS']


def load32(word):
    if word & 0xffc00000 != 0xb9400000: raise ValueError('expected ordinary unsigned-immediate32 load')
    return {'destination-register': word & 31, 'base-register': (word >> 5) & 31,
            'byte-offset': ((word >> 10) & 4095)*4, 'width-bits': 32}


def validate_log(log):
    if any(log.count(n) != 1 for n in MARKERS) or any(n in log for n in ['FAIL', 'EXCEPTION', 'UNEXPECTED']):
        raise ValueError('retained interface/index hook witness failed')


def run_fixture(a, raw, helpers, fixture_name):
    """Run a caller-selected owned fixture; caller verifies pinned Image/log scope."""
    out = a.out.resolve()
    if any(c in str(out)+str(a.image.resolve()) for c in '\n\r"'): raise ValueError('unsupported assembler path')
    (out/'kernel.S').write_text('.section .retained,"ax"\n.incbin "'+str(a.image.resolve())+'"\n')
    provides = '\n'.join(n+' = '+hex(0x41000000+helpers[n])+';' for n in helpers)
    (out/'fixture.lds').write_text('''ENTRY(_start)
PHDRS {text PT_LOAD FLAGS(5);data PT_LOAD FLAGS(6);retained PT_LOAD FLAGS(5);}
SECTIONS { . = 0x40080000; .text : { *(.text.start) *(.text*) } :text
 .rodata : { *(.rodata*) } :text . = ALIGN(4096);
 .data : { *(.data*) } :data .bss : { *(.bss*) *(COMMON) } :data
 . = 0x41000000; .retained : { *(.retained) } :retained
 /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) } }
'''+provides+'\n')
    command = [str(a.compiler), '-O2', '-Wall', '-Wextra', '-Werror', '-nostdlib', '-static',
               '-fno-pie', '-no-pie', '-ffreestanding', '-fno-builtin', '-fno-strict-aliasing',
               '-fno-stack-protector', '-mgeneral-regs-only', '-Wl,--build-id=none',
               '-Wl,-T,'+str(out/'fixture.lds'), str(BASE/'fixture-start.S'), str(BASE/fixture_name),
               str(out/'kernel.S'), '-o', str(out/'fixture.elf')]
    with (out/'compile.log').open('wb') as log:
        subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=30)
    elf = (out/'fixture.elf').read_bytes(); PACKET['verify_payloads'](elf, raw, {})
    with (out/'guest.log').open('wb') as log:
        process = subprocess.run([str(a.launcher), '-machine', 'virt', '-accel', 'tcg', '-cpu', 'max',
                                  '-m', '128', '-smp', '1', '-nic', 'none', '-nographic', '-monitor', 'none',
                                  '-serial', 'stdio', '-kernel', str(out/'fixture.elf')],
                                 stdout=log, stderr=subprocess.STDOUT, timeout=25)
    if process.returncode: raise ValueError('offline instruction fixture execution failed')
    version = subprocess.check_output([str(a.compiler), '--version'], text=True)
    (out/'compiler.txt').write_text(version)
    return elf, (out/'guest.log').read_text()


def check(a):
    out = a.out.resolve(); out.mkdir(parents=True, exist_ok=False)
    raw = a.image.read_bytes(); _, symbols, offsets = PACKET['SYMBOLS']['inspect'](raw)
    header = json.loads(a.header.read_text())
    if header['whole-target-layout-qualified'] is not False:
        raise ValueError('compiler header evidence cannot assert target equivalence')
    if header['types']['net_device']['direct-members']['ifindex'] != 264:
        raise ValueError('the current compiler reference requires a separate ifindex adapter')
    witnesses = {}
    for name, relative, expected in [('dev_get_iflink', 40, 0xb9410820), ('dev_get_by_index_rcu', 28, 0xb9410802)]:
        word = struct.unpack_from('<I', raw, symbols[name]+relative)[0]
        if word != expected or load32(word)['byte-offset'] != 264:
            raise ValueError('retained index semantic instruction differs')
        witnesses[name] = {'relative-byte-offset': relative, 'instruction': hex(word), **load32(word)}
    elf, log = run_fixture(a, raw, {n: symbols[n] for n in HELPERS}, 'index-hook-fixture.c')
    validate_log(log)
    result = {'version': 1, 'reference-id': 'mc7510-retained-index-hooks.1',
              'observed-date': datetime.now(timezone.utc).date().isoformat(),
              'scope': 'Bounded unchanged retained instructions on synthetic objects, host unit executable only',
              'image-sha256': sha(raw), 'fixture-elf-sha256': sha(elf), 'kernel-instructions-unchanged': True,
              'header-reference-sha256': sha(a.header.read_bytes()), 'ifindex-instruction-witnesses': witnesses,
              'ifindex-load-offset': 264, 'ifindex-cases': 70, 'hook-dispatch-cases': 285,
              'iflink-driver-callback-distinguished-from-ifindex': True,
              'callback-argument-order': ['private', 'skb', 'state'],
              'state-pointer-and-bytes-preserved': True, 'hook-verdict-scope': ['accept', 'stolen'],
              'nf_hook_state-member-layout-qualified': False, 'nf_hook_ops-registration-layout-qualified': False,
              'concurrent-RCU-or-device-lifetimes-qualified': False,
              'compiler-sha256': sha(a.compiler.read_bytes()), 'launcher-sha256': sha(a.launcher.read_bytes()),
              'source-sha256': {n: sha((BASE/n).read_bytes()) for n in ['index-hook-fixture.c', 'fixture-start.S']},
              'markers': MARKERS, 'guest-log-sha256': sha((out/'guest.log').read_bytes()),
              'native-build-capacity-used': False, 'kernel-or-target-module-built': False,
              'Linux-booted': False, 'hardware-accessed': False, 'full-fw4-qualified': False,
              'new-module-admission': False, 'frozen-E5-cohorts-changed': False, 'WED-resumed': False}
    (out/'retained-index-hooks.json').write_text(json.dumps(result, indent=2)+'\n')
    print('PASS retained index70/hook285 cases; no native VM build or hardware operation')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['image', 'header', 'compiler', 'launcher', 'out']: parser.add_argument('--'+name, type=Path, required=True)
    check(parser.parse_args())
