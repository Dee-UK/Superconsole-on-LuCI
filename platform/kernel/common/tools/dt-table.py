#!/usr/bin/env python3
"""Exact single-entry MediaTek DT table v0; payload bytes are never rewritten."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import struct

properties=runpy.run_path(str(Path(__file__).with_name('fdt.py')))['properties']
sha=lambda raw:hashlib.sha256(raw).hexdigest()


def unwrap(raw):
    if len(raw)<104:raise ValueError('truncated native DT table')
    if struct.unpack_from('>8I',raw)!=(0xd7b7ab1e,len(raw),32,32,1,32,2048,0):raise ValueError('unsupported native DT table geometry')
    size,offset,*flags=struct.unpack_from('>8I',raw,32)
    if offset!=64 or size!=len(raw)-64 or any(flags):raise ValueError('unsupported native DT entry')
    dtb=raw[64:]
    if '/' not in properties(dtb):raise ValueError('native DT root missing')
    return dtb


def wrap(raw):
    if '/' not in properties(raw):raise ValueError('native DT root missing')
    output=struct.pack('>8I',0xd7b7ab1e,len(raw)+64,32,32,1,32,2048,0)+struct.pack('>8I',len(raw),64,0,0,0,0,0,0)+raw
    if unwrap(output)!=raw:raise ValueError('DT table readback differs')
    return output


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--dtb',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
    if a.output.exists() or a.receipt.exists() or a.dtb.is_symlink():raise ValueError('DT table output exists or source is a symlink')
    raw=a.dtb.read_bytes();out=wrap(raw)
    with a.output.open('xb') as f:f.write(out)
    with a.receipt.open('x') as f:json.dump({'version':1,'format':'MediaTek single-entry DT table v0, page 2048','raw-dtb-sha256':sha(raw),'table-sha256':sha(out),'table-bytes':len(out),'payload-preserved-exactly':True,'scope':'Native DT framing/readback only; boot-container/signature/firmware/hardware admission remains separate','hardware-qualified':False},f,indent=2);f.write('\n')
