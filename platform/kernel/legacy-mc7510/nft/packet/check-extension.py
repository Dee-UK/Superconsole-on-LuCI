#!/usr/bin/env python3
"""Witness stock conntrack extension lookup using the existing offline runner."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import struct
import subprocess

BASE = Path(__file__).resolve().parent
RUNNER = runpy.run_path(str(BASE/'check-index-hooks.py'))
RELEASE = runpy.run_path(str(BASE.parent/'link-reference-modules.py'))
DWARF = runpy.run_path(str(BASE.parents[1]/'tools/inspect-header-dwarf.py'))
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def helper(raw):
    """Follow the local call from the positively identified native export.

    No relocation is applied. The lookup leaf is relocation-free. Reply tests
    select its unconfirmed/non-NULL-master path; the later relocated helper call
    is unreachable in that scope. The existing complete lock verifies the provider.
    """
    elf = RELEASE['CORE']['ELF']; elf['sections'](raw)
    export = RELEASE['CORE']['EXPORTS']['exports'](raw)['nf_conntrack_alter_reply']
    shoff = struct.unpack_from('<Q', raw, 40)[0]
    stride, count, names_index = struct.unpack_from('<HHH', raw, 58)
    headers = [struct.unpack_from('<IIQQQQIIQQ', raw, shoff+i*stride) for i in range(count)]
    names = raw[headers[names_index][4]:headers[names_index][4]+headers[names_index][5]]
    selected = [i for i, h in enumerate(headers) if names[h[0]:names.find(b'\0', h[0])].decode() == export['section']]
    if len(selected) != 1: raise ValueError('one stock text section required')
    index = selected[0]; text = headers[index]
    site = export['section-offset']+24
    if (export['section-offset']+112 > text[5] or
        struct.unpack_from('<I', raw, text[4]+export['section-offset']+108)[0] != 0xd65f03c0):
        raise ValueError('bounded stock reply routine required')
    word = struct.unpack_from('<I', raw, text[4]+site)[0]
    if word >> 26 != 0b100101: raise ValueError('local stock BL witness required')
    relative = word & 0x3ffffff
    if relative & 0x2000000: relative -= 0x4000000
    target = site+4*relative
    if target < 0 or target+40 > text[5]: raise ValueError('bounded stock lookup required')
    for h in headers:
        if h[1] != 4 or h[7] != index: continue
        if h[9] != 24 or h[5] % 24: raise ValueError('unexpected native relocations')
        for p in range(h[4], h[4]+h[5], 24):
            offset = struct.unpack_from('<Q', raw, p)[0]
            if site <= offset < site+4 or target <= offset < target+40:
                raise ValueError('lookup call/leaf needs relocation; cannot execute raw')
    words = list(struct.unpack_from('<10I', raw, text[4]+target))
    if (words[0] & 0xffc003ff != 0xf9400000 or
        words[4] & 0xffc003ff != 0x39400022 or words[5] & 0xffc003ff != 0x39400021 or
        [words[i] for i in [1, 2, 3, 6, 7, 8, 9]] !=
        [0x12001c21, 0xb40000e0, 0x8b21c001, 0x7100005f, 0x8b010000, 0x9a9f1000, 0xd65f03c0]):
        raise ValueError('stock bounded extension lookup instructions differ')
    array = (words[4] >> 10) & 4095
    if (words[5] >> 10) & 4095 != array: raise ValueError('stock offset reads disagree')
    return {'file-offset': text[4]+target, 'text-offset': target,
            'alter-reply-file-offset': text[4]+export['section-offset'],
            'conntrack-extension-byte-offset': ((words[0] >> 10) & 4095)*8,
            'extension-offset-array-byte-offset': array, 'leaf-sha256': sha(raw[text[4]+target:text[4]+target+40])}


def check(a):
    a.out.mkdir(parents=True, exist_ok=False)
    image = a.image.read_bytes()
    RELEASE['STOCK']['inspect'](image, a.providers)
    provider = a.providers/'nf_conntrack.ko'; raw = provider.read_bytes(); witness = helper(raw)
    manifest = json.loads((a.release/'manifest.json').read_text())
    obj = RELEASE['release_artifact'](a.release, manifest, a.artifact)
    dump = subprocess.check_output([str(a.readelf), '--debug-dump=info', '--wide', str(obj)], text=True, timeout=30)
    types = DWARF['parse'](dump, ['nf_conn', 'nf_ct_ext', 'nf_conntrack_tuple_hash', 'nf_conntrack_tuple'])
    ct, ext = types['nf_conn'], types['nf_ct_ext']
    ct_offset = ct['direct-members']['ext']; offsets = ext['direct-members']['offset']
    ids = ext['direct-members']['len']-offsets
    if (ct_offset != witness['conntrack-extension-byte-offset'] or offsets != witness['extension-offset-array-byte-offset'] or
        not 0 < ids <= 16 or not 0 < ct_offset < ct['byte-size'] <= 512):
        raise ValueError('stock lookup and selected compiler fields disagree')
    tuple_hash = types['nf_conntrack_tuple_hash']; tuple_type = types['nf_conntrack_tuple']
    reply = ct['direct-members']['tuplehash']+tuple_hash['byte-size']+tuple_hash['direct-members']['tuple']
    if tuple_type['byte-size'] != 40 or reply+40 > ct['byte-size']:
        raise ValueError('bounded compiler reply tuple layout required')
    (a.out/'extension-layout.h').write_text(f'#define CT_BYTES {ct["byte-size"]}\n#define CT_EXT {ct_offset}\n#define EXT_OFFSETS {offsets}\n#define EXT_IDS {ids}\n'+
        f'#define CT_STATUS {ct["direct-members"]["status"]}\n#define CT_MASTER {ct["direct-members"]["master"]}\n#define CT_REPLY {reply}\n'+
        f'#define STOCK_CONFIRM_TRAP {hex(0x41000000+witness["alter-reply-file-offset"]+36)}ULL\n')
    (a.out/'extension-fixture.c').write_bytes((BASE/'extension-fixture.c').read_bytes())
    a.image = provider
    elf, log = RUNNER['run_fixture'](a, raw, {'retained_ct_ext_find': witness['file-offset'],
        'retained_ct_alter_reply': witness['alter-reply-file-offset']}, str((a.out/'extension-fixture.c').resolve()))
    markers = ['RETAINED_CT_EXTENSION_POINTERS_PASS', 'RETAINED_CT_REPLY_325_PASS',
               'RETAINED_CT_CONFIRMED_WARNING_PASS', 'EXTENSION_ALL_PASS']
    if any(log.splitlines().count(n) != 1 for n in markers) or any(n in log for n in ['FAIL', 'EXCEPTION', 'UNEXPECTED']):
        raise ValueError('retained conntrack lookup witness failed')
    result = {'version': 1, 'scope': 'Actual unchanged stock lookup and guarded reply update on synthetic objects; no allocator or Linux execution',
              'stock-provider-sha256': sha(raw), 'retained-kernel-sha256': sha(image), 'witness': witness,
              'compiler-artifact': a.artifact, 'compiler-artifact-sha256': sha(obj.read_bytes()),
              'source-manifest-sha256': sha((a.release/'manifest.json').read_bytes()), 'source-build-id': manifest['build_id'],
              'compiler-types': types, 'cases': 2*ids*257, 'lookup-inputs-and-guards-preserved': True,
              'unconfirmed-reply-tuple-cases': 325, 'confirmed-reply-warning-before-mutation-observed': True,
              'fixture-stops-at-warning-not-Linux-resumption-or-native-write-refusal': True,
              'reply-scope': 'Non-NULL opaque master and NULL extensions only; helper-assignment/allocation branch not entered or qualified',
              'NULL-missing-zero-offset-and-u8-ID-truncation-exercised': True,
              'arbitrary-offset-bytes-are-decoder-tests-not-valid-extension-allocation-proof': True,
              'fixture-ELF-sha256': sha(elf), 'guest-log-sha256': sha((a.out/'guest.log').read_bytes()),
              'source-sha256': {n: sha((BASE/n).read_bytes()) for n in ['check-extension.py', 'extension-fixture.c']},
              'Linux-booted': False, 'stock-module-loaded': False, 'target-module-built': False,
              'concurrent-or-final-extension-lifetime-qualified': False, 'whole-conntrack-status-net-or-NAT-qualified': False,
              'hardware-accessed': False, 'full-fw4-qualified': False, 'frozen-E5-cohorts-changed': False, 'WED-resumed': False}
    (a.out/'retained-extension.json').write_text(json.dumps(result, indent=2)+'\n')
    print(f'PASS {result["cases"]} stock extension cases, 325 reply updates and confirmed-state warning; no module loading or hardware operation')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ['image', 'providers', 'release', 'readelf', 'compiler', 'launcher', 'out']: p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--artifact', required=True); check(p.parse_args())
