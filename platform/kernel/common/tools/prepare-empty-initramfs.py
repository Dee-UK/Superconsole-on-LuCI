#!/usr/bin/env python3
"""Emit a deterministic empty diagnostic CPIO, never a product bootstrap."""
import argparse
import hashlib
import json
import runpy
from pathlib import Path


def empty_newc():
    archive=runpy.run_path(str(Path(__file__).with_name('prepare-ubi-bootstrap.py')))['archive']
    return archive([])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--receipt',type=Path,required=True)
    a=p.parse_args()
    if a.output.exists() or a.receipt.exists():raise ValueError('output exists')
    raw=empty_newc()
    a.output.write_bytes(raw)
    a.receipt.write_text(json.dumps({'scope':'empty diagnostic initramfs; no init, firmware, keys or board bootstrap','sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'bootable-firmware':False,'hardware-qualified':False,'deployment-authorised':False},indent=2)+'\n')
