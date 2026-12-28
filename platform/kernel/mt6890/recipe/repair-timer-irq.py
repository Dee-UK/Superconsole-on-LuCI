#!/usr/bin/env python3
"""Keep native timer acknowledgement and tolerate an unpublished event callback."""
import argparse
import hashlib
import json
from pathlib import Path

NAME='drivers/clocksource/timer-mediatek.c'
BEFORE='15f499b5abefc9bab004ef1a9ca55180582e48bba8dd5429b1e7a0cbdf1988e7'
AFTER='e072a15becbda2cbcce115c609d6260e88183636180b9c2cc4e8fda97e07e470'


def transform(raw):
    if hashlib.sha256(raw).hexdigest()!=BEFORE:raise ValueError('timer preimage differs')
    old=b'\tmtk_syst_ack_irq(to);\n\tclkevt->event_handler(clkevt);'
    new=b'\tmtk_syst_ack_irq(to);\n\tif (clkevt->event_handler)\n\t\tclkevt->event_handler(clkevt);'
    if raw.count(old)!=1:raise ValueError('timer IRQ context differs')
    result=raw.replace(old,new,1)
    if hashlib.sha256(result).hexdigest()!=AFTER:raise ValueError('timer output differs')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('tree','receipt'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args();target=a.tree/NAME
    if a.receipt.exists() or any(p.is_symlink() for p in [target,*target.parents]):raise ValueError('existing receipt or symlink source')
    result=transform(target.read_bytes());target.write_bytes(result)
    a.receipt.write_text(json.dumps({'work-packet':'B-HRD-01 / B-KRN-06','path':NAME,'before':BEFORE,'after':AFTER,'evidence':'IMP-0010; preserved Y5 adapt-21 timer guard','semantics':'always acknowledge IRQ; call handler only when present; clock programming and IRQ return unchanged','hardware-qualified':False},indent=2)+'\n')
