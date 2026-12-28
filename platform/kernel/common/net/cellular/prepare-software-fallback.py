#!/usr/bin/env python3
"""Retain software RX ownership when an optional legacy acceleration hook is absent."""
import argparse
import hashlib
import json
from pathlib import Path
import re

BASE=Path(__file__).resolve().parent
NAME='dpmaif_send_med_skb_to_net'
RELATIVE='drivers/misc/mediatek/eccci/hif/ccci_hif_dpmaif.c'
sha=lambda raw:hashlib.sha256(raw).hexdigest()


def function(text):
    # Keep source offsets while hiding braces in comments and quoted literals.
    tokens=re.compile(r'/\*[\s\S]*?\*/|//[^\n]*|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
    masked=tokens.sub(lambda m:' '*len(m[0]),text)
    matches=list(re.finditer(r'(?m)^static int '+NAME+r'\([^;{}]*\)\s*\{',masked))
    if len(matches)!=1:raise ValueError('one native MED receive definition required')
    start=matches[0].start();end=matches[0].end();depth=1
    while depth and end<len(masked):
        depth+=(masked[end]=='{')-(masked[end]=='}');end+=1
    if depth:raise ValueError('unterminated native MED receive definition')
    return text[start:end]


def corrected(body):
    anchor='\tint ppe_result = 0;'
    if body.count(anchor)!=1 or body.count('if (ppe_result) {')!=1:
        raise ValueError('native legacy RX fallback context differs')
    return body.replace(anchor,'\tint ppe_result = 1; /* No hook retains software RX ownership. */')


def prepare(source,lock):
    raw=source.read_bytes()
    if lock.get('version')!=1 or sha(raw)!=lock['source-before-sha256']:
        raise ValueError('unreviewed cellular source; native-PPE sources must use their own owner stage')
    text=raw.decode();before=function(text);after=corrected(before)
    if sha(before.encode())!=lock['function-before-sha256'] or sha(after.encode())!=lock['function-after-sha256']:
        raise ValueError('native RX routine identity differs')
    result=text.replace(before,after)
    if sha(result.encode())!=lock['source-after-sha256']:raise ValueError('native RX source postimage differs')
    source.write_text(result)
    return {'version':1,'source':RELATIVE,'source-before-sha256':sha(raw),'source-after-sha256':sha(result.encode()),
        'function-before-sha256':lock['function-before-sha256'],'function-after-sha256':lock['function-after-sha256'],
        'absent-legacy-hook':'software-queue-delivery','present-hook-zero':'existing-owner-consumes',
        'present-hook-nonzero':'software-queue-delivery','native-no-HNAT-branch':'unchanged',
        'legacy-HNAT-owner-added':False,'DMA-or-descriptor-layout-changed':False,
        'hardware-qualified':False,'deployment-authorised':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--tree',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    if a.out.exists():raise ValueError('preserve existing cellular source evidence')
    source=a.tree/RELATIVE
    if any(q.is_symlink() for q in [source,*source.parents]):raise ValueError('ordinary exact source required')
    result=prepare(source,json.loads((BASE/'software-fallback-source.lock.json').read_text()))
    a.out.write_text(json.dumps(result,indent=2)+'\n')
