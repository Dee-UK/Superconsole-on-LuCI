#!/usr/bin/env python3
"""Keep the legacy PPE result declaration inside its existing consumer guard."""
import argparse
import hashlib
import json
from pathlib import Path

NAME='drivers/misc/mediatek/eccci/hif/ccci_hif_dpmaif.c'
BEFORE='c30d80010a35550a3775788f5aeb86fa94f5c13753630f5087a719706584c0ae'
AFTER='d8f2cec50351ad9fbfa05f5b314f5d0c99eace2b0095079dc9f4a91de4505d35'


def transform(raw):
    if hashlib.sha256(raw).hexdigest()!=BEFORE:raise ValueError('DPMAIF source differs')
    old=b'\tint ppe_result = 0;'
    new=b'#if defined(CONFIG_HW_NAT)\n\tint ppe_result = 0;\n#endif'
    if raw.count(old)!=1:raise ValueError('PPE declaration context differs')
    result=raw.replace(old,new,1)
    if hashlib.sha256(result).hexdigest()!=AFTER:raise ValueError('DPMAIF output differs')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('tree','receipt'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args();target=a.tree/NAME
    if a.receipt.exists() or any(q.is_symlink() for q in [target,*target.parents]):raise ValueError('existing receipt or source symlink')
    result=transform(target.read_bytes());target.write_bytes(result)
    a.receipt.write_text(json.dumps({'work-packet':'B-HRD-01','path':NAME,'before':BEFORE,'after':AFTER,'change':'Declaration uses the same CONFIG_HW_NAT preprocessor guard as all consumers; packet paths unchanged','hardware-qualified':False},indent=2)+'\n')
