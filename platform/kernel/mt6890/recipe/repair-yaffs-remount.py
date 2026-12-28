#!/usr/bin/env python3
"""Balance YAFFS remount MTD references and propagate native error pointers."""
import argparse
import hashlib
import json
from pathlib import Path
import re
NAME='fs/yaffs2/yaffs_vfs.c'
BEFORE='380585f40b738592ac86c3c06e682e31d0a54d1fbd93a90a601cfdc5bfbf9ceb'
AFTER='248013570fcd12eb08ea7f002a07236e75a9441b05ff2c86d7003540fd040ddc'


def transform(raw):
    if hashlib.sha256(raw).hexdigest()!=BEFORE:raise ValueError('YAFFS VFS source differs')
    s=raw.decode();match=re.search(r'static int yaffs_remount_fs\([^;]*?\n\{.*?\n\}',s,re.S)
    if not match:raise ValueError('remount definition missing')
    old=match[0];new=old
    if new.count('if (!mtd) {')!=1 or new.count('return 1;')!=2 or new.count('return 0;')!=1:
        raise ValueError('remount control flow changed')
    new=new.replace('if (!mtd) {','if (IS_ERR(mtd)) {',1).replace('return 1;','return PTR_ERR(mtd);',1)
    new=new.replace('\t\treturn 1;','\t\tput_mtd_device(mtd);\n\t\treturn -EINVAL;',1)
    new=new.replace('\treturn 0;','\tput_mtd_device(mtd);\n\treturn 0;',1)
    return (s[:match.start()]+new+s[match.end():]).encode()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tree',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True)
    a=p.parse_args();q=a.tree/NAME
    if a.receipt.exists() or any(x.is_symlink() for x in [q,*q.parents]):raise ValueError('existing receipt or symlink source')
    out=transform(q.read_bytes())
    if hashlib.sha256(out).hexdigest()!=AFTER:raise ValueError('YAFFS output differs')
    q.write_bytes(out)
    a.receipt.write_text(json.dumps({'path':NAME,'before':BEFORE,'after':AFTER,
        'scope':'remount error and reference lifetime only','hardware_qualified':False},indent=2)+'\n')


if __name__=='__main__':main()
