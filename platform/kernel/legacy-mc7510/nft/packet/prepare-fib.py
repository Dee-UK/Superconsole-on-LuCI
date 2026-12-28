#!/usr/bin/env python3
"""Replace one real FIB flags read with the reviewed retained/native device view."""
import argparse
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def transform(raw):
    text = raw.decode('utf-8')
    anchor = '#include <net/netfilter/nf_tables.h>'
    old = 'in->flags & IFF_LOOPBACK'
    if text.count(anchor) != 1 or text.count(old) != 1:
        raise ValueError('FIB loopback consumer anchors differ')
    return text.replace(anchor, anchor+'\n#include <net/netfilter/device_view54.h>').replace(old, 'sc_dev_flags(in) & IFF_LOOPBACK').encode()


def prepare(root, lock):
    header = root/'include/net/netfilter/nft_fib.h'
    view = root/'include/net/netfilter/device_view54.h'
    old_view = root/'net/netfilter/device_view54.h'
    canonical = (BASE.parent/'device_view54.h').read_bytes()
    for path in [header, view, old_view]:
        if any(p.is_symlink() for p in [path, *path.parents]):
            raise ValueError('symlink source path refused')
    if (view.exists() or sha(canonical) != lock['device-view-sha256'] or
            old_view.read_bytes() != canonical):
        raise ValueError('matching reviewed device view and absent destination required')
    before = header.read_bytes()
    after = transform(before)
    if sha(before) != lock['source-before-sha256'] or sha(after) != lock['source-after-sha256']:
        raise ValueError('exact FIB source pre/postimages required')
    # Validate every input before changing either file in the fresh job tree.
    header.write_bytes(after); view.write_bytes(canonical)
    return {'version': 1, 'scope': 'One real FIB loopback flags read; no other field migration',
            'source-before-sha256': sha(before), 'source-after-sha256': sha(after),
            'device-view-sha256': sha(canonical), 'migrated-flags-reads': 1,
            'new-module-admission': False, 'hardware-accessed': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True); parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists(): raise ValueError('preserve existing FIB source evidence')
    result = prepare(args.source.resolve(), json.loads((BASE/'fib-device-source.lock.json').read_text()))
    args.out.write_text(json.dumps(result, indent=2)+'\n')
