#!/usr/bin/env python3
"""Prepare field-specific device consumers; never admit a target module."""
import argparse
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
TYPE = {'net/netfilter/nft_meta.c': {'in->type': 'sc_dev_type(in)', 'out->type': 'sc_dev_type(out)'},
        'net/netfilter/nf_tables_trace.c': {'indev->type': 'sc_dev_type(indev)', 'outdev->type': 'sc_dev_type(outdev)'}}
OWNER = {'net/netfilter/nf_tables_api.c': 2,
         'net/netfilter/nf_tables_offload.c': 6,
         'net/netfilter/nft_chain_filter.c': 1}
HEADERS = ['device_view54.h', 'owner_view54.h']
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def transform(texts):
    if set(texts) != set(TYPE) | set(OWNER):
        raise ValueError('complete five-consumer source set required')
    result = {}
    for name, text in texts.items():
        if 'view54.h' in text or 'sc_dev_type(' in text or 'sc_dev_net54(' in text:
            raise ValueError('conflicting or already prepared device source')
        if name in TYPE:
            anchor = '#include <linux/netfilter.h>'
            if text.count(anchor) != 1:
                raise ValueError('device type include anchor differs')
            out = text.replace(anchor, anchor + '\n#include "device_view54.h"')
            for old, new in TYPE[name].items():
                if text.count(old) != 1:
                    raise ValueError('device type consumer anchor differs')
                out = out.replace(old, new)
        else:
            if text.count('dev_net(dev)') != OWNER[name]:
                raise ValueError('device owner consumer count differs')
            out = '#include "owner_view54.h"\n' + text.replace('dev_net(dev)', 'sc_dev_net54(dev)')
        result[name] = out
    return result


def prepare(root, lock):
    paths = set(TYPE) | set(OWNER)
    if lock.get('version') != 1 or set(lock['files']) != paths:
        raise ValueError('unsupported device consumer source lock')
    if lock['namespace-source-lock-sha256'] != sha((BASE/'namespace-source.lock.json').read_bytes()):
        raise ValueError('different namespace source stage')
    if (lock.get('input-stage') and lock.get('input-set-source-lock-sha256') !=
            sha((BASE/'sets-source.lock.json').read_bytes())):
        raise ValueError('different preceding set source seal')
    for name, pin in lock.get('input-stage', {}).items():
        if (not name or Path(name).is_absolute() or '..' in Path(name).parts):
            raise ValueError('unsafe preceding source-stage path')
        p = root/name
        if any(q.is_symlink() for q in [p, *p.parents]) or not p.is_file() or sha(p.read_bytes()) != pin:
            raise ValueError('preceding source stage differs: '+name)
    before = {}
    for name in paths:
        p = root / name
        if any(q.is_symlink() for q in [p, *p.parents]) or not p.is_file():
            raise ValueError('ordinary device consumer input required')
        raw = p.read_bytes()
        if sha(raw) != lock['files'][name]['before']:
            raise ValueError('changed device consumer preimage: ' + name)
        before[name] = raw.decode()
    after = transform(before)
    for name, text in after.items():
        if sha(text.encode()) != lock['files'][name]['after']:
            raise ValueError('changed device consumer postimage: ' + name)
    headers = {}
    for name in HEADERS:
        p = root / 'net/netfilter' / name
        # lexists semantics protect dangling symlinks as well.
        if p.exists() or p.is_symlink() or any(q.is_symlink() for q in p.parents):
            raise ValueError('device header would replace an existing input')
        raw = (BASE / name).read_bytes()
        if sha(raw) != lock['headers'][name]:
            raise ValueError('reviewed device header differs')
        headers[p] = raw
    # Check every source/header before the first mutation.
    for name, text in after.items():
        (root / name).write_text(text)
    for path, raw in headers.items():
        path.write_bytes(raw)
    return {'version': 1, 'source-changes': lock['files'], 'headers': lock['headers'],
            'namespace-source-lock-sha256': lock['namespace-source-lock-sha256'],
            'preceding-stage-input-count': len(lock.get('input-stage', {})),
            'device-type-reads-migrated': 4, 'device-owner-reads-migrated': 9,
            'scope': 'Native and historical retained-profile compiler reference only',
            'new-device-lifetime-owner': False, 'whole-vendor-layout-qualified': False,
            'packet-ABI-qualified': False, 'new-module-admission': False,
            'full-fw4-qualified': False, 'hardware-accessed': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        raise ValueError('preserve existing source receipt')
    a.out.write_text(json.dumps(prepare(a.source, json.loads((BASE/'device-source.lock.json').read_text())), indent=2) + '\n')
