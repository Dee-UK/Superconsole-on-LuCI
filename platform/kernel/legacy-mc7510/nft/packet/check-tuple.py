#!/usr/bin/env python3
"""Compare stock IPv4/TCP tuple inversion with the existing typed compiler probe."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import struct

BASE = Path(__file__).resolve().parent
EXT = runpy.run_path(str(BASE/'check-extension.py'))
sha = lambda raw: hashlib.sha256(raw).hexdigest()
MARKERS = ['RETAINED_IPV4_TCP_TUPLE_2048_PASS', 'TUPLE_ALL_PASS']


def witness(raw):
    core = EXT['RELEASE']['CORE']; core['ELF']['sections'](raw)
    export = core['EXPORTS']['exports'](raw)['nf_ct_invert_tuple']
    shoff = struct.unpack_from('<Q', raw, 40)[0]
    stride, count, names_index = struct.unpack_from('<HHH', raw, 58)
    headers = [struct.unpack_from('<IIQQQQIIQQ', raw, shoff+i*stride) for i in range(count)]
    names = raw[headers[names_index][4]:headers[names_index][4]+headers[names_index][5]]
    selected = [i for i,h in enumerate(headers) if names[h[0]:names.find(b'\0',h[0])] == b'.text']
    if len(selected) != 1 or export['section'] != '.text':
        raise ValueError('one positively identified stock tuple export required')
    index = selected[0]; text = headers[index]; start = export['section-offset']
    if start < 0 or start+0xb4 > text[5]: raise ValueError('bounded stock tuple function required')
    word = lambda offset: struct.unpack_from('<I',raw,text[4]+start+offset)[0]
    # These native instructions establish the IPv4/TCP path and its return.
    # ICMP calls and IPv6 branches are not executed or relocated by this fixture.
    offsets = [0,4,8,12,16,20,24,28,32,44,48,52,56,60,64,68,72,76,
               80,84,88,92,96,100,104,108,112,116,120,124,164,168]
    expected = [0xa9bf7bfd,0x910003fd,0xa9007c1f,0xa9017c1f,0xf900101f,
                0x79402422,0x79002402,0x7100085f,0x54000260,
                0x39409c22,0x7100005f,0x1a9f17e2,0x39009c02,
                0x39409822,0x39009802,0x7100045f,0x540002a0,0x7100e85f,0x540002e0,
                0x79404822,0x79002002,0x79402021,0x79004801,0x52800020,0x1400000f,
                0xb9401422,0xb9000002,0xb9400022,0xb9001402,0x17ffffec,
                0xa8c17bfd,0xd65f03c0]
    if [word(o) for o in offsets] != expected:
        raise ValueError('stock IPv4/TCP tuple path differs')
    ranges = [(start,start+0x80),(start+0xa4,start+0xac)]
    for h in headers:
        if h[1] != 4 or h[7] != index: continue
        if h[9] != 24 or h[5] % 24: raise ValueError('unexpected tuple relocation format')
        for at in range(h[4],h[4]+h[5],24):
            site = struct.unpack_from('<Q',raw,at)[0]
            if any(low <= site < high for low,high in ranges):
                raise ValueError('executed stock tuple path needs relocation')
    return {'file-offset':text[4]+start,'text-offset':start,
            'executed-relocation-free-ranges':ranges,'bytes-cleared':40,
            'fields':{'tuple.size':40,'tuple.src_port':16,'tuple.l3num':18,
                      'tuple.dst':20,'tuple.dst_port':36,'tuple.protocol':38,'tuple.direction':39}}


def layout(raw, order, native):
    blob = EXT['RELEASE']['CORE']['ELF']['sections'](raw)['.sc_packet_layout']
    if len(blob) != 8*len(order) or len(set(order)) != len(order):
        raise ValueError('typed compiler probe inventory differs')
    values = dict(zip(order,struct.unpack('<'+'Q'*len(order),blob)))
    if any(values.get(n) != value for n,value in native['fields'].items()):
        raise ValueError('selected compiler tuple and stock field consumers disagree')
    return {n:values[n] for n in native['fields']}


def validate_log(log):
    if any(log.splitlines().count(n) != 1 for n in MARKERS) or any(n in log for n in ['FAIL','EXCEPTION','UNEXPECTED']):
        raise ValueError('stock IPv4/TCP tuple fixture failed')


def check(a):
    a.out.mkdir(parents=True,exist_ok=False)
    image = a.image.read_bytes(); EXT['RELEASE']['STOCK']['inspect'](image,a.providers)
    provider = a.providers/'nf_conntrack.ko'; raw = provider.read_bytes(); native = witness(raw)
    manifest_raw = (a.release/'manifest.json').read_bytes(); manifest = json.loads(manifest_raw)
    probe = EXT['RELEASE']['release_artifact'](a.release,manifest,a.artifact)
    order = json.loads((BASE.parent/'packet-layout-reference-v1.json').read_text())['field-order']
    fields = layout(probe.read_bytes(),order,native)
    labels = {'TUPLE_BYTES':'tuple.size','SRC_PORT':'tuple.src_port','L3NUM':'tuple.l3num',
              'DST_ADDR':'tuple.dst','DST_PORT':'tuple.dst_port','PROTOCOL':'tuple.protocol','DIRECTION':'tuple.direction'}
    (a.out/'tuple-layout.h').write_text(''.join(f'#define {label} {fields[name]}\n' for label,name in labels.items()))
    (a.out/'tuple-fixture.c').write_bytes((BASE/'tuple-fixture.c').read_bytes())
    a.image = provider
    elf,log = EXT['RUNNER']['run_fixture'](a,raw,{'retained_invert_tuple':native['file-offset']},str((a.out/'tuple-fixture.c').resolve()))
    validate_log(log)
    result = {'version':1,'scope':'Actual unchanged stock tuple helper on synthetic IPv4/TCP tuples only',
              'retained-kernel-sha256':sha(image),'stock-provider-sha256':sha(raw),
              'source-build-id':manifest['build_id'],'source-manifest-sha256':sha(manifest_raw),
              'compiler-artifact':a.artifact,'compiler-artifact-sha256':sha(probe.read_bytes()),
              'native-witness':native,'compiler-fields':fields,'cases':2048,
              'original-and-guards-unchanged':True,'complete-destination-clearing-and-inverted-address-port-direction-checked':True,
              'source-sha256':{n:sha((BASE/n).read_bytes()) for n in ['check-tuple.py','tuple-fixture.c']},
              'fixture-ELF-sha256':sha(elf),'guest-log-sha256':sha(log.encode()),
              'IPv6-ICMP-or-unknown-protocol-qualified':False,'packet-parsing-checksum-NAT-activation-or-lifetime-qualified':False,
              'Linux-booted':False,'stock-module-loaded':False,'new-module-admission':False,'full-fw4-qualified':False,
              'hardware-accessed':False,'frozen-E5-cohorts-changed':False,'WED-resumed':False}
    (a.out/'retained-tuple.json').write_text(json.dumps(result,indent=2)+'\n')
    print('PASS stock IPv4/TCP tuple2048; no packet NAT, Linux module or hardware operation')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ['image','providers','release','compiler','launcher','out']:p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--artifact',required=True);check(p.parse_args())
