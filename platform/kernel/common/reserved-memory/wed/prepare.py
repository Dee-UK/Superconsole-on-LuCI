#!/usr/bin/env python3
"""Opt-in strict source stage for native WED firmware parser bounds only."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

BASE=Path(__file__).resolve().parent
NAME='drivers/net/ethernet/mediatek/mtk_wed_mcu.c'
sha=lambda raw:hashlib.sha256(raw).hexdigest()


def transform(raw):
    text=raw.decode()
    start=text.index('static int\nmtk_wed_mcu_run_firmware(')
    end=text.index('\n}\n',start)+3
    text=text[:start]+(BASE/'firmware.inc').read_text()+text[end:]
    anchor='\ttrailer = (void *)(fw->data + fw->size -\n'
    if text.count(anchor)!=1:raise ValueError('native WED loader context differs')
    # The loader logs trailer fields before run_firmware: validate there too.
    guard='''\t{
\t\tsize_t payload;
\t\tunsigned int count;

\t\tret = sc_wed_fw_layout(fw, &payload, &count);
\t\tif (ret)
\t\t\tgoto out;
\t}

'''
    return text.replace(anchor,guard+anchor,1).encode()


def prepared(raw,soc):
    lock=json.loads((BASE/'source.lock.json').read_text())
    if soc not in lock['sources']:raise ValueError('unsupported native WED source')
    if sha((BASE/'firmware.inc').read_bytes())!=lock['helper-sha256']:raise ValueError('native WED helper differs')
    if sha(raw)!=lock['sources'][soc]['before']:raise ValueError('native WED preimage differs')
    result=transform(raw)
    if sha(result)!=lock['sources'][soc]['after']:raise ValueError('native WED postimage differs')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--soc',required=True,choices=['mt6890','mt6990']);p.add_argument('--tree',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
    if a.receipt.exists():raise ValueError('native WED receipt exists')
    if any(v.is_symlink() for v in (a.tree,*a.tree.parents)):raise ValueError('native WED tree symlink')
    api=runpy.run_path(str(BASE.parents[1]/'source/compose.py'));path=api['safe_file'](a.tree,NAME);before=path.read_bytes();after=prepared(before,a.soc);path.write_bytes(after)
    a.receipt.write_text(json.dumps({'version':1,'stage':'native-wed-firmware-bounds-v1','soc':a.soc,'source':NAME,'before-sha256':sha(before),'after-sha256':sha(after),'scope':'Opt-in later source only; not selected by frozen E5 or first native PPE cohorts','native-compiler-qualified':False,'hardware-qualified':False},indent=2)+'\n')


if __name__=='__main__':main()
