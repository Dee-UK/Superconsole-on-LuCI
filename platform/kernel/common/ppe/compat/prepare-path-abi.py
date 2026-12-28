#!/usr/bin/env python3
"""Add the optional MDMA path inside the existing union, with native ABI guards."""
import argparse
import hashlib
import json
from pathlib import Path
import re

BASE = Path(__file__).resolve().parent
NAME = 'include/linux/netdevice.h'
sha = lambda data: hashlib.sha256(data).hexdigest()


def declaration(text):
    start = text.index('enum net_device_path_type {')
    end = text.index('\n#define NET_DEVICE_PATH_STACK_MAX', start)
    return text[start:end]


def transform(raw):
    text = raw.decode()
    old = '\tDEV_PATH_MTK_WDMA,\n};'
    if text.count(old) != 1:
        raise ValueError('native path enum context differs')
    result = text.replace(old, '\tDEV_PATH_MTK_WDMA,\n\tDEV_PATH_MTK_MDMA,\n};', 1)
    old = '\t\t} mtk_wdma;\n\t};\n};'
    if result.count(old) != 1:
        raise ValueError('native path union context differs')
    result = result.replace(old, '\t\t} mtk_wdma;\n\t\tstruct {\n'
                            '\t\t\tu8 ntype;\n\t\t\tu8 chid;\n\t\t\tu8 ppe_idx;\n'
                            '\t\t} mtk_mdma;\n\t};\n};', 1)
    # Source proof: no net_device, net_device_ops or other header text changes.
    before = declaration(text); after = declaration(result)
    if text.replace(before, '', 1) != result.replace(after, '', 1):
        raise ValueError('unrelated network ABI source mutation')
    return result.encode()


def prepare(tree, soc, baseline):
    if baseline.exists():
        raise ValueError('ABI baseline exists')
    row = json.loads((BASE/'path-abi.lock.json').read_text())['sources'][soc]
    path = tree/NAME
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('network header symlink')
    raw = path.read_bytes()
    if sha(raw) != row['before']:
        raise ValueError('network ABI preimage differs')
    result = transform(raw)
    if sha(result) != row['after']:
        raise ValueError('network ABI output differs')
    previous = declaration(raw.decode())
    previous = re.sub(r'\bDEV_PATH_[A-Z0-9_]+\b', lambda m: 'SC_PPE_BEFORE_'+m[0], previous)
    previous = previous.replace('net_device_path_type', 'sc_ppe_before_path_type')
    previous = re.sub(r'\bnet_device_path\b', 'sc_ppe_before_path', previous)
    baseline.write_text('/* Private exact-source ABI comparison fixture. */\n'+previous+'\n')
    path.write_bytes(result)
    return {'version': 1, 'soc': soc, 'path': NAME, **row,
            'existing-enum-values-preserved': True,
            'net-device-ops-source-unchanged': True,
            'native-layout-compilation-required': True,
            'provider-enabled': False, 'hardware-qualified': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('tree', 'baseline', 'receipt'):
        p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--soc', choices=('mt6890', 'mt6990'), required=True)
    a = p.parse_args()
    if a.receipt.exists():
        raise ValueError('ABI receipt exists')
    a.receipt.write_text(json.dumps(prepare(a.tree, a.soc, a.baseline), indent=2)+'\n')
