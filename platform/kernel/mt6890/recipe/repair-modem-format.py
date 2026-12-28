#!/usr/bin/env python3
"""Use the integer format matching MAX_BD_NUM, after the pinned K2 changes."""
import argparse
import hashlib
import json
from pathlib import Path
NAME='drivers/misc/mediatek/eccci/modem_sys1.c'
BEFORE='3e433b5c9496f784aee4cd0116a807d395108699ad007360583a337998d8d8fa'
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--tree',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args();q=a.tree/NAME
if a.receipt.exists() or any(x.is_symlink() for x in [q,*q.parents]):raise ValueError('existing receipt or symlink')
raw=q.read_bytes()
if hashlib.sha256(raw).hexdigest()!=BEFORE:raise ValueError('modem preimage differs')
old=b'"BD_NUM=%ld\\n", MAX_BD_NUM';new=b'"BD_NUM=%d\\n", MAX_BD_NUM'
if raw.count(old)!=1:raise ValueError('modem format anchor differs')
result=raw.replace(old,new,1);q.write_bytes(result)
a.receipt.write_text(json.dumps({'path':NAME,'before':BEFORE,'after':hashlib.sha256(result).hexdigest(),'scope':'format matches integer constant; no protocol or runtime policy change'},indent=2)+'\n')
