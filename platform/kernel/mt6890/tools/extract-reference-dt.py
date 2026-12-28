#!/usr/bin/env python3
"""Extract only the pinned private E5 reference DT; never sign, frame or deploy."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

BOOT_SHA='4d1b3cb0a8dfe2f3cce9ff423d4bd2cf1bfdb536a943bacf19e7f9bcb7f7bddb'
DT_SHA='a6e9071a5036dac0e059c9589967970afaad4dbd7cdee9e5e2e9692651ef3e1b'

def extract(raw):
    if hashlib.sha256(raw).hexdigest()!=BOOT_SHA:raise ValueError('reference boot identity differs')
    if len(raw)!=32*1024*1024 or raw[:8]!=b'ANDROID!':raise ValueError('invalid E5 boot container')
    kernel_size=struct.unpack_from('<I',raw,8)[0]
    page,version=struct.unpack_from('<II',raw,36)
    dt_size,dt_address=struct.unpack_from('<IQ',raw,1648)
    if (page,version,dt_address)!=(2048,2,0x41f00000):raise ValueError('unexpected framing')
    start=(page+kernel_size+page-1)//page*page
    if not dt_size or start+dt_size>len(raw):raise ValueError('DT outside container')
    dt=raw[start:start+dt_size]
    if dt[:4]!=bytes.fromhex('d7b7ab1e') or hashlib.sha256(dt).hexdigest()!=DT_SHA:
        raise ValueError('reference DT identity differs')
    magic,total,header,entry_size,count,entries,page_size,version=struct.unpack_from('>8I',dt)
    if total!=len(dt) or header!=32 or entry_size!=32 or count!=1 or entries!=32 or version!=0:
        raise ValueError('unexpected MediaTek DT table')
    size,offset=struct.unpack_from('>II',dt,entries)
    if offset<header+entry_size*count or offset+size>len(dt):raise ValueError('invalid DT entry range')
    fdt=dt[offset:offset+size]
    if fdt[:4]!=bytes.fromhex('d00dfeed') or struct.unpack_from('>I',fdt,4)[0]!=len(fdt):
        raise ValueError('invalid flattened device tree')
    return dt,fdt

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--boot',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if a.boot.is_symlink() or a.output.exists():raise ValueError('symlink input or existing output')
    dt,fdt=extract(a.boot.read_bytes())
    a.output.mkdir(mode=0o700)
    for name,raw in [('e5-reference.dtimg',dt),('e5-reference.dtb',fdt)]:
        q=a.output/name;q.write_bytes(raw);q.chmod(0o600)
    (a.output/'reference-dt.json').write_text(json.dumps({'source-boot-sha256':BOOT_SHA,'dtimg-sha256':DT_SHA,
        'dtb-sha256':hashlib.sha256(fdt).hexdigest(),'dt-profile':'usb-ethernet-meter-phy-reset-wifi-cal',
        'scope':'private persistent94 reference with per-device calibration; not generic production DT',
        'new-kernel-runtime-qualified':False,'deployment-authorised':False},indent=2)+'\n')
    print('Pinned E5 private reference DT extracted; no device access')
