#!/usr/bin/env python3
"""Reconcile pinned modem sources without importing an E5 firmware call to Y5."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re

BASE = Path(__file__).resolve().parent.parent
MODEM = 'drivers/misc/mediatek/eccci/modem_sys1.c'
CCMNI = 'drivers/misc/mediatek/ccmni/ccmni.c'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def checked_path(root, name):
    rel = PurePosixPath(name)
    if rel.is_absolute() or '..' in rel.parts or str(rel) != name:
        raise ValueError('invalid relative path: ' + name)
    p = root
    for part in rel.parts:
        p = p / part
        if p.is_symlink():
            raise ValueError('symlink: ' + name)
    return p


def validate(root, lock):
    expected = set(lock['files'])
    actual = set()
    for scope in lock['scope']:
        folder = checked_path(root, scope)
        if not folder.is_dir():
            raise ValueError('missing source scope: ' + scope)
        for p in folder.rglob('*'):
            if p.is_symlink():
                raise ValueError('symlink in modem source')
            if p.is_file():
                actual.add(p.relative_to(root).as_posix())
    if expected != actual:
        raise ValueError('modem inventory differs: ' + str(sorted(expected ^ actual)))
    data = {}
    for name, row in lock['files'].items():
        raw = checked_path(root, name).read_bytes()
        if digest(raw) != row['sha256']:
            raise ValueError('modem source hash differs: ' + name)
        data[name] = raw
    return data


def transform(data):
    result = {}
    s = data[MODEM].decode()
    anchor = '\t{\n\t\tstruct arm_smccc_res res;\n'
    if s.count(anchor) != 1 or s.count('MD_HW_REMAP_SYNC,') != 1:
        raise ValueError('unexpected secure remap implementation')
    # Firmware remapping is a provider binding, never a root board-name test.
    s = s.replace(anchor, '\tif (of_property_read_bool(md->plat_dev->dev.of_node, "mediatek,hw-remap-sync")) {\n\t\tstruct arm_smccc_res res;\n', 1)
    result[MODEM] = s.encode()
    s = data[CCMNI].decode()
    pattern = r'static unsigned long ccmni_core_rx_dropped\(struct net_device \*dev\)\n\{.*?\n\}'
    replacement = '''static unsigned long ccmni_total_rx_dropped(struct net_device *dev)
{
\tstruct rtnl_link_stats64 storage;

\treturn (unsigned long)dev_get_stats(dev, &storage)->rx_dropped;
}'''
    s, count = re.subn(pattern, lambda _: replacement, s, flags=re.S)
    if count != 1 or s.count('ccmni_core_rx_dropped(dev)') != 2 or s.count('rx_drop=(%ld,%ld)') != 2:
        raise ValueError('unexpected CCMNI diagnostic implementation')
    # Native total is observable. Subtracting a racing driver counter does not
    # recover the removed private core counter. Label the reported values.
    s = s.replace('ccmni_core_rx_dropped(dev)', 'ccmni_total_rx_dropped(dev)')
    s = s.replace('rx_drop=(%ld,%ld)', 'rx_drop_driver_total=(%ld,%ld)')
    result[CCMNI] = s.encode()
    return result


def reconcile(root, lock):
    data = validate(root, lock)
    changes = transform(data)
    # All inputs and output identities are checked before the first write.
    for name, raw in changes.items():
        if digest(raw) != lock['outputs'][name]:
            raise ValueError('modem output hash differs: ' + name)
    receipt = []
    for name, raw in changes.items():
        checked_path(root, name).write_bytes(raw)
        receipt.append({'path':name, 'before':digest(data[name]), 'after':digest(raw)})
    return receipt


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tree', type=Path, required=True)
    p.add_argument('--receipt', type=Path, required=True)
    a = p.parse_args()
    if a.receipt.exists():
        raise ValueError('receipt already exists')
    lock_path = BASE/'modem-source.lock.json'
    lock = json.loads(lock_path.read_text())
    changes = reconcile(a.tree, lock)
    a.receipt.write_text(json.dumps({'stage':'K2-modem', 'lock_sha256':digest(lock_path.read_bytes()),
        'recipe_sha256':digest(Path(__file__).read_bytes()), 'checked_files':len(lock['files']),
        'changes':changes, 'hardware_qualified':False,
        'remaining':'Y5 build, firmware/reserved-memory integration and hardware qualification'}, indent=2)+'\n')


if __name__ == '__main__':
    main()
