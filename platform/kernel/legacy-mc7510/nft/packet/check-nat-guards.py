#!/usr/bin/env python3
"""Witness stock NAT extension/confirmed paths with the existing offline runner."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import struct
import subprocess

BASE = Path(__file__).resolve().parent
EXT = runpy.run_path(str(BASE/'check-extension.py'))
BRANCH = runpy.run_path(str(BASE/'check-packet-drop.py'))['branch_target']
sha = lambda raw: hashlib.sha256(raw).hexdigest()
MARKERS = ['RETAINED_NAT_EXTENSION_16962_PASS', 'RETAINED_NAT_CONFIRMED_132_PASS', 'NAT_GUARD_ALL_PASS']


def witnesses(raw, lookup):
    core = EXT['RELEASE']['CORE']; core['ELF']['sections'](raw)
    exports = core['EXPORTS']['exports'](raw)
    offset = struct.unpack_from('<Q', raw, 40)[0]
    stride, count, names_index = struct.unpack_from('<HHH', raw, 58)
    headers = [struct.unpack_from('<IIQQQQIIQQ', raw, offset+i*stride) for i in range(count)]
    names = raw[headers[names_index][4]:headers[names_index][4]+headers[names_index][5]]
    selected = [i for i,h in enumerate(headers) if names[h[0]:names.find(b'\0',h[0])] == b'.text']
    if len(selected) != 1: raise ValueError('one native text section required')
    index = selected[0]; text = headers[index]
    for name in ['nf_ct_nat_ext_add', 'nf_nat_setup_info']:
        if exports[name]['section'] != '.text': raise ValueError('stock NAT export section differs')
    add, setup = [exports[n]['section-offset'] for n in ['nf_ct_nat_ext_add', 'nf_nat_setup_info']]
    if add+68 > text[5] or setup+0x720 > text[5]: raise ValueError('bounded stock NAT functions required')
    word = lambda at: struct.unpack_from('<I',raw,text[4]+at)[0]
    target = BRANCH(word(add+20),add+20)
    if not 0 <= target <= text[5]-40 or sha(raw[text[4]+target:text[4]+target+40]) != lookup['leaf-sha256']:
        raise ValueError('NAT extension lookup differs from qualified stock conntrack leaf')
    if ([word(add+i) for i in [4,24,28,32,36,40,56,60,64]] !=
            [0x52800021,0xb5000100,0xf9404261,0x721d003f,0x540000a1,0xaa1303e0,0xf9400bf3,0xa8c27bfd,0xd65f03c0]):
        raise ValueError('native NAT extension ID/confirmed branches differ')
    if [word(setup+i) for i in [16,56,60,64,0x20c,0x210,0x700,0x71c]] != [
            0xd5384100,0xf9404280,0x721d001f,0x54000e61,0x52800035,0x17ffff9b,0x2a1503e0,0xd65f03c0]:
        raise ValueError('native NAT confirmed-return/stack-protector path differs')
    canary_word = word(setup+44)
    if canary_word & 0xffc003ff != 0xf9400001: raise ValueError('bounded native thread canary read required')
    canary = ((canary_word >> 10) & 4095)*8
    if canary+8 > 2048: raise ValueError('native thread canary outside synthetic storage')
    # Executed functions use local branches. Never apply their external relocations.
    ranges = [(add,add+44),(add+56,add+68),(target,target+40),
              (setup,setup+68),(setup+0x20c,setup+0x214),(setup+124,setup+148),(setup+0x700,setup+0x720)]
    for h in headers:
        if h[1] != 4 or h[7] != index: continue
        if h[9] != 24 or h[5] % 24: raise ValueError('unexpected native relocations')
        for at in range(h[4],h[4]+h[5],24):
            site = struct.unpack_from('<Q',raw,at)[0]
            if any(start <= site < end for start,end in ranges):
                raise ValueError('executed native NAT instruction needs relocation')
    return {'extension-export-file-offset':text[4]+add,'setup-export-file-offset':text[4]+setup,
            'extension-ID':1,'status-byte-offset':((word(add+28)>>10)&4095)*8,
            'confirmed-bit':3,'thread-canary-byte-offset':canary,'lookup-leaf-sha256':lookup['leaf-sha256'],
            'executed-relocation-free-section-ranges':ranges}


def validate_log(log):
    if any(log.splitlines().count(m) != 1 for m in MARKERS) or any(m in log for m in ['FAIL','EXCEPTION','UNEXPECTED']):
        raise ValueError('stock NAT no-allocation witness failed')


def enum_semantics(enums, native, ids):
    if (any(e.get('unresolved-enumerators') or 'enumerators' not in e for e in enums.values())
            or enums['nf_ct_ext_id']['enumerators'].get('NF_CT_EXT_NAT') != native['extension-ID']
            or enums['nf_ct_ext_id']['enumerators'].get('NF_CT_EXT_NUM') != ids
            or enums['ip_conntrack_status']['enumerators'].get('IPS_CONFIRMED_BIT') != native['confirmed-bit']
            or enums['ip_conntrack_status']['enumerators'].get('IPS_CONFIRMED') != 1 << native['confirmed-bit']):
        raise ValueError('stock NAT IDs/status and selected compiler enum semantics disagree')


def check(a):
    a.out.mkdir(parents=True,exist_ok=False)
    image = a.image.read_bytes(); EXT['RELEASE']['STOCK']['inspect'](image,a.providers)
    ct = (a.providers/'nf_conntrack.ko').read_bytes(); raw = (a.providers/'nf_nat.ko').read_bytes()
    lookup = EXT['helper'](ct); native = witnesses(raw,lookup)
    manifest = json.loads((a.release/'manifest.json').read_text())
    obj = EXT['RELEASE']['release_artifact'](a.release,manifest,a.artifact)
    dump = subprocess.check_output([str(a.readelf),'--debug-dump=info','--wide',str(obj)],text=True,timeout=30)
    types = EXT['DWARF']['parse'](dump,['nf_conn','nf_ct_ext']); conn,ext = types['nf_conn'],types['nf_ct_ext']
    enums = EXT['DWARF']['parse_enums'](dump,['nf_ct_ext_id','ip_conntrack_status'])
    fields = conn['direct-members']; offsets = ext['direct-members']['offset']; ids = ext['direct-members']['len']-offsets
    if (fields['status'] != native['status-byte-offset'] or fields['ext'] != lookup['conntrack-extension-byte-offset']
            or offsets != lookup['extension-offset-array-byte-offset'] or not 1 < ids <= 16
            or not 0 < conn['byte-size'] <= 512):
        raise ValueError('stock NAT and selected compiler fields disagree')
    enum_semantics(enums,native,ids)
    definitions = {'CT_BYTES':conn['byte-size'],'CT_EXT':fields['ext'],'CT_STATUS':fields['status'],
                   'CT_NET':fields['ct_net'],'EXT_OFFSETS':offsets,'EXT_IDS':ids,'TASK_CANARY':native['thread-canary-byte-offset']}
    (a.out/'nat-guard-layout.h').write_text(''.join(f'#define {n} {v}\n' for n,v in definitions.items()))
    (a.out/'nat-guard-fixture.c').write_bytes((BASE/'nat-guard-fixture.c').read_bytes())
    a.image = a.providers/'nf_nat.ko'
    elf,log = EXT['RUNNER']['run_fixture'](a,raw,{'retained_nat_ext_add':native['extension-export-file-offset'],
             'retained_nat_setup_info':native['setup-export-file-offset']},str((a.out/'nat-guard-fixture.c').resolve()))
    validate_log(log)
    result = {'version':1,'scope':'Unchanged stock NAT helpers, existing extension lookup or confirmed no-allocation paths only',
              'retained-kernel-sha256':sha(image),'stock-providers':{'nf_nat.ko':sha(raw),'nf_conntrack.ko':sha(ct)},
              'source-build-id':manifest['build_id'],'source-manifest-sha256':sha((a.release/'manifest.json').read_bytes()),
              'compiler-artifact':a.artifact,'compiler-artifact-sha256':sha(obj.read_bytes()),'compiler-types':types,
              'compiler-enums':enums,'NAT-extension-ID-and-confirmed-status-match-native-consumers':True,
              'native-witnesses':native,'extension-helper-cases':16962,'confirmed-setup-cases':132,
              'synthetic-objects-and-guards-unchanged':True,'range-pointer-not-read-in-confirmed-scope':True,
              'fixture-ELF-sha256':sha(elf),'guest-log-sha256':sha(log.encode()),
              'source-sha256':{n:sha((BASE/n).read_bytes()) for n in ['check-nat-guards.py','nat-guard-fixture.c']},
              'extension-allocation-destruction-or-RCU-qualified':False,'unconfirmed-NAT-or-packet-checksum-qualified':False,
              'whole-conntrack-net-layout-qualified':False,'Linux-booted':False,'stock-module-loaded':False,
              'new-module-admission':False,'full-fw4-qualified':False,'hardware-accessed':False,'frozen-E5-cohorts-changed':False,'WED-resumed':False}
    (a.out/'retained-nat-guards.json').write_text(json.dumps(result,indent=2)+'\n')
    print('PASS stock NAT extension16962/confirmed132; no allocation, Linux module entry or hardware operation')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ['image','providers','release','readelf','compiler','launcher','out']:p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--artifact',required=True);check(p.parse_args())
