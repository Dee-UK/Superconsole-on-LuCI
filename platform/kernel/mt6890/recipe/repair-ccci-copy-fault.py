#!/usr/bin/env python3
"""Propagate failed CCCI downlink-control user copies without changing valid calls."""
import argparse
import hashlib
import json
from pathlib import Path

NAME = 'drivers/misc/mediatek/eccci/fsm/ccci_fsm_ioctl.c'
BEFORE = '8329c24c12ee60f53dada162c4b6219dc2cd707ed4e5f5d7d521ed8b6cd40d0f'
AFTER = '9b1b9aec98b6fc5e1bf72b0137128982e568b09ab41b7f5d3019b3734551db71'


def transform(raw):
    if hashlib.sha256(raw).hexdigest() != BEFORE:
        raise ValueError('CCCI ioctl preimage differs')
    old = b'''\tcase CCCI_IOC_DL_TRAFFIC_CONTROL:
\t\tif (copy_from_user(&data, (void __user *)arg,
\t\t\t\tsizeof(unsigned int)))
\t\t\tCCCI_ERROR_LOG(md_id, FSM,
\t\t\t\t"CCCI_IOC_DL_TRAFFIC_CONTROL: copy_from_user fail\\n");'''
    new = old.replace(b'sizeof(unsigned int)))', b'sizeof(unsigned int))) {') + b'''
\t\t\tret = -EFAULT;
\t\t\tbreak;
\t\t}'''
    if raw.count(old) != 1: raise ValueError('CCCI ioctl copy context differs')
    result = raw.replace(old, new, 1)
    noop = b'''\t\tif (data == 1)
\t\t\t;/* turn off downlink queue */
\t\telse if (data == 0)
\t\t\t;/* turn on donwlink queue */
\t\telse
\t\t\t;'''
    if result.count(noop) != 1: raise ValueError('legacy no-op context differs')
    result = result.replace(noop, b'''\t\t/* Queue control is unimplemented; preserve the valid-call ABI.
\t\t * Do not report this legacy success as an applied operation.
\t\t */''', 1)
    if hashlib.sha256(result).hexdigest() != AFTER:
        raise ValueError('CCCI ioctl output differs')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for n in ('tree', 'receipt'): p.add_argument('--'+n, type=Path, required=True)
    a = p.parse_args(); target = a.tree/NAME
    if a.receipt.exists() or any(n.is_symlink() for n in (target, *target.parents)):
        raise ValueError('existing receipt or source symlink')
    result = transform(target.read_bytes()); target.write_bytes(result)
    a.receipt.write_text(json.dumps({'work-packets': ['B-HRD-01', 'B-KRN-02'],
        'path': NAME, 'before': BEFORE, 'after': AFTER,
        'change': 'Failed/partial user copy returns EFAULT immediately; valid legacy calls unchanged',
        'queue-control-implemented': False, 'hardware-qualified': False}, indent=2)+'\n')
