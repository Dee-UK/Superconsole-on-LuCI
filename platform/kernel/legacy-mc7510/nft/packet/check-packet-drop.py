#!/usr/bin/env python3
"""Bounded DROP/OTHERHOST paths with non-final refs, never a Linux packet trial."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import struct

BASE = Path(__file__).resolve().parent
INDEX = runpy.run_path(str(BASE/'check-index-hooks.py'))
sha = lambda raw: hashlib.sha256(raw).hexdigest()
MARKERS = ['RETAINED_DROP_855_CASES_PASS', 'RETAINED_OTHERHOST_256_CASES_PASS',
           'RETAINED_IPV4_HOOK_STATE_225_CASES_PASS', 'PACKET_DROP_ALL_PASS']


def branch_target(word, pc):
    if word & 0xfc000000 != 0x94000000: raise ValueError('ordinary relative BL required')
    displacement = word & 0x3ffffff
    if displacement & (1<<25): displacement -= 1<<26
    return pc+4*displacement


def header_state(header):
    if header.get('whole-target-layout-qualified') is not False:
        raise ValueError('compiler reference must not claim vendor layout equivalence')
    state = header['types']['nf_hook_state']
    if state != {'byte-size': 48, 'direct-members': {'hook': 0, 'pf': 4, 'in': 8, 'out': 16,
                                                  'sk': 24, 'net': 32, 'okfn': 40},
                 'unresolved-or-bit-members': []}:
        raise ValueError('compiler hook-state reference differs')


def validate_log(log):
    if any(log.splitlines().count(n) != 1 for n in MARKERS) or any(n in log for n in ['FAIL', 'EXCEPTION', 'UNEXPECTED']):
        raise ValueError('retained non-final DROP/OTHERHOST witness failed')


def check(a):
    a.out.resolve().mkdir(parents=True, exist_ok=False)
    raw = a.image.read_bytes(); _, symbols, _ = INDEX['PACKET']['SYMBOLS']['inspect'](raw)
    header_state(json.loads(a.header.read_text()))
    expected = {'skb_unref': (8, [0xb940d400]),
                'ip_rcv_core.isra.0': (24, [0x39420000, 0x12000800, 0x71000c1f, 0x54000e60])}
    for name, (relative, words) in expected.items():
        if list(struct.unpack_from('<'+'I'*len(words), raw, symbols[name]+relative)) != words:
            raise ValueError('retained early path semantic instructions differ: '+name)
    helpers = {n: symbols[n] for n in ['nf_hook_slow', 'kfree_skb', 'memcpy', 'memset', 'memcmp']}
    helpers['retained_ip_rcv_core'] = symbols['ip_rcv_core.isra.0']
    pc = symbols['ip_rcv']+64
    target = branch_target(struct.unpack_from('<I', raw, pc)[0], pc)
    if target != 0x691fc0 or struct.unpack_from('<I', raw, target)[0] != 0x2a0003e5:
        raise ValueError('retained IPv4 hook wrapper call differs')
    helpers['retained_ipv4_hook'] = target
    elf, log = INDEX['run_fixture'](a, raw, helpers, 'drop-fixture.c'); validate_log(log)
    result = {'version': 1, 'reference-id': 'mc7510-retained-nonfinal-drop.1',
              'scope': 'Unchanged retained instructions, synthetic packets and non-final references only',
              'image-sha256': sha(raw), 'fixture-elf-sha256': sha(elf),
              'kernel-instructions-unchanged': True, 'drop-cases': 855, 'OTHERHOST-cases': 256,
              'IPv4-hook-state-cases': 225, 'IPv4-hook-wrapper-offset': target,
              'compiler-hook-state-reference-sha256': sha(a.header.read_bytes()),
              'observed-hook-state-fields': {'hook': 0, 'pf': 4, 'in': 8, 'out': 16,
                                             'sk': 24, 'net': 32, 'okfn': 40},
              'out-and-sk-values-only-null-in-this-wrapper': True,
              'IPv6-output-nonnull-sk-or-registration-objects-qualified': False,
              'DROP-error-encodings': [0, 13, 32767], 'skb-users-offset': 212,
              'skb-pkt_type-byte': 128, 'skb-pkt_type-mask': 7, 'PACKET_OTHERHOST': 3,
              'reference-counts-exercised': list(range(2, 10)), 'final-reference-or-destructor-executed': False,
              'NF_QUEUE-exercised': False, 'atomic-path': 'Original unpatched LL/SC branch, one synthetic CPU',
              'source-sha256': {n: sha((BASE/n).read_bytes()) for n in
                                ['drop-fixture.c', 'fixture-start.S', 'check-packet-drop.py', 'check-index-hooks.py']},
              'compiler-sha256': sha(a.compiler.read_bytes()), 'launcher-sha256': sha(a.launcher.read_bytes()),
              'guest-log-sha256': sha(log.encode()), 'markers': MARKERS,
              'nf_trace-or-ignore_df-bit-layout-qualified': False, 'normal-IP-receive-path-qualified': False,
              'native-build-capacity-used': False, 'kernel-or-target-module-built': False,
              'Linux-booted': False, 'hardware-accessed': False, 'new-module-admission': False,
              'full-fw4-qualified': False, 'frozen-E5-cohorts-changed': False, 'WED-resumed': False}
    (a.out/'retained-nonfinal-drop.json').write_text(json.dumps(result, indent=2)+'\n')
    print('PASS retained DROP855/OTHERHOST256/IPv4-hook-state225; no native VM or hardware')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['image', 'header', 'compiler', 'launcher', 'out']: parser.add_argument('--'+name, type=Path, required=True)
    check(parser.parse_args())
