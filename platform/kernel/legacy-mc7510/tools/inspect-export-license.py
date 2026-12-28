#!/usr/bin/env python3
"""Correlate exact native export search records/relocations and GPL predicate."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import struct

BASE = Path(__file__).resolve().parents[1]
KERNEL = runpy.run_path(str(BASE/'tools/inspect-exports.py'))


def adrp_add(first, second, pc):
    if first & 0x9f000000 != 0x90000000 or second & 0xffc00000 != 0x91000000:
        raise ValueError('ordinary ADRP/ADD64 immediate pair required')
    register = first & 31
    if second & 31 != register or (second >> 5) & 31 != register:
        raise ValueError('ADRP/ADD register flow differs')
    pages = ((first >> 29) & 3) | (((first >> 5) & 0x7ffff) << 2)
    if pages & (1 << 20): pages -= 1 << 21
    return (pc & ~4095) + pages*4096 + ((second >> 10) & 4095)


def classify(raw, layout, proof):
    if (proof.get('version') != 1 or proof['search-record-bytes'] != 32 or
            len(layout['tables']) != 2): raise ValueError('unsupported native search contract')
    for p, words in proof['instruction-witnesses'].items():
        offset = int(p, 16)
        if (offset < 64 or offset+len(words)*4 > len(raw) or
                list(struct.unpack_from('<'+'I'*len(words),raw,offset)) != [int(w,16) for w in words]):
            raise ValueError('native search instruction witness differs')
    pc = proof['array-base-instructions-offset']
    if not 64 <= pc <= len(raw)-8: raise ValueError('array source outside native Image')
    pair = struct.unpack_from('<II',raw,pc)
    array = adrp_add(*pair,pc)+proof['first-array-record-addend']
    if array != proof['array-offset'] or array < 64 or array % 8 or array+96 > len(raw):
        raise ValueError('native search array source differs')
    start = proof['relative-relocations-offset'];base = int(proof['linked-virtual-base'],16)
    if (start < 64 or start % 8 or start+9*24 > len(raw) or
            base < 0xffff000000000000 or base & 4095): raise ValueError('native relocation bounds differ')
    total_end = layout['tables'][-1]['offset']+12*layout['tables'][-1]['entries']
    result = {}
    for row in range(3):
        where = array+row*32
        if raw[where:where+24] != bytes(24): raise ValueError('expected unrelocated native pointer slots')
        license_value, unused = struct.unpack_from('<IB',raw,where+24)
        if license_value != row or unused or raw[where+29:where+32] != bytes(3):
            raise ValueError('native license enum/unused fields differ')
        table = layout['tables'][row] if row < 2 else None
        bounds = [table['offset'],table['offset']+table['entries']*12,total_end] if table else [total_end]*3
        for field, expected in zip([0,8,16],bounds):
            index = row*3+field//8
            offset, kind, addend = struct.unpack_from('<QQQ',raw,start+index*24)
            if offset != base+where+field or kind != 1027 or addend != base+expected:
                raise ValueError('native AArch64 relative relocation differs')
        if table: result[table['id']]={'GPL-only':row == 1,'native-license-enum':row,
                                     'positive-search-record-offset':where,'entries':table['entries']}
    return result


def inspect(raw):
    # This validates the complete pinned Image, config, native tables and kallsyms.
    kernel = KERNEL['inspect'](raw,['printk'])
    _,config = KERNEL['IMAGE']['config_from_image'](raw)
    if config.get('CONFIG_MODVERSIONS') != 'n': raise ValueError('no-CRC native contract differs')
    layout=json.loads((BASE/'export-layout.lock.json').read_text())
    proof=json.loads((BASE/'export-license.lock.json').read_text())
    classes=classify(raw,layout,proof)
    exports=KERNEL['decode_tables'](raw,layout)
    return {'version':1,'scope':'Exact retained native export licensing/namespace metadata only, not C/loader ABI admission',
            'kernel-image-sha256':hashlib.sha256(raw).hexdigest(),'native-table-entries':kernel['native-table-entries-decoded'],
            'classification':classes,'proof-sha256':hashlib.sha256((BASE/'export-license.lock.json').read_bytes()).hexdigest(),
            'exports':{n:{'namespace':v['namespace'],'GPL-only':classes[v['table']]['GPL-only'],
                          'native-table':v['table']} for n,v in exports.items()},
            'MODVERSIONS':'n','native-CRC-records-present':False,'symbol-CRC-validations':0,
            'new-module-admission':False,'hardware-accessed':False}


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--image',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    if a.out.exists(): raise ValueError('preserve earlier native export evidence')
    a.out.write_text(json.dumps(inspect(a.image.read_bytes()),indent=2)+'\n')
