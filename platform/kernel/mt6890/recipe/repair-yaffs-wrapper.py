#!/usr/bin/env python3
"""Remove the uncalled recursive wrapper; preserve actual native MTD mount paths."""
import argparse
import hashlib
import json
from pathlib import Path
import re

PINS = {'fs/yaffs2/yaffs_mtdif.c': '5053e6c194642d94f9fd4e6bd1ccf9ae175cb9a24896396ca3255100cf0da8ed', 'fs/yaffs2/yaffs_mtdif.h': '800e5d328096ac44e266805ea57a9c0066e7868fb86080f38e060f2652646923'}
OUTPUTS = {'fs/yaffs2/yaffs_mtdif.c': '3e6c4fc3f760fa22b49f30e3171f8a1dccfde4943e0f1e9319451ac909234fd8', 'fs/yaffs2/yaffs_mtdif.h': '993ad0ae13c11bdf028a51b6c060c3f28f2c813d510225ef62537511ae137071'}
NAME = 'fs/yaffs2/yaffs_mtdif.c'
HEADER = 'fs/yaffs2/yaffs_mtdif.h'


def transform(data):
    s=data[NAME].decode()
    pattern=r'struct mtd_info \* yaffs_get_mtd_device\(dev_t sdev\)\n\{.*?\n\}\n'
    s,count=re.subn(pattern,'',s,flags=re.S)
    if count!=1:raise ValueError('wrapper definition changed')
    h=data[HEADER].decode();decl='struct mtd_info * yaffs_get_mtd_device(dev_t sdev);\n'
    if h.count(decl)!=1:raise ValueError('wrapper declaration changed')
    return {NAME:s.encode(),HEADER:h.replace(decl,'',1).encode()}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tree',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True)
    a=p.parse_args()
    if a.receipt.exists():raise ValueError('receipt already exists')
    refs={}
    for q in a.tree.rglob('*'):
        if q.is_file() and not q.is_symlink():
            count=q.read_bytes().count(b'yaffs_get_mtd_device')
            if count:refs[q.relative_to(a.tree).as_posix()]=count
    if refs!={NAME:2,HEADER:1}:raise ValueError('unexpected wrapper reference: '+str(refs))
    data={}
    for n,sha in PINS.items():
        q=a.tree/n
        if any(x.is_symlink() for x in [q,*q.parents]):raise ValueError('symlink source')
        raw=q.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=sha:raise ValueError('YAFFS input differs: '+n)
        data[n]=raw
    changes=transform(data)
    for n,raw in changes.items():
        if hashlib.sha256(raw).hexdigest()!=OUTPUTS[n]:raise ValueError('YAFFS output differs')
    for n,raw in changes.items():(a.tree/n).write_bytes(raw)
    a.receipt.write_text(json.dumps({'stage':'quality-yaffs-wrapper','references_before':refs,
        'inputs':PINS,'outputs':OUTPUTS,'native_mount_path_changed':False,'hardware_qualified':False},indent=2)+'\n')


if __name__=='__main__':main()
