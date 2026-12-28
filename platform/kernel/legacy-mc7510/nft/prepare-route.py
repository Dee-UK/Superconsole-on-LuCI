#!/usr/bin/env python3
"""Wire the reviewed borrowed IPv4 route boundary; no whole route ABI claim."""
import argparse
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
SOURCE = 'net/ipv4/netfilter/nft_fib_ipv4.c'
HEADER = 'net/ipv4/netfilter/route_view54.h'
sha = lambda b: hashlib.sha256(b).hexdigest()


def transform(text):
    anchor = '#include <linux/netfilter.h>'
    call = 'fib_lookup(nft_net(pkt),'
    if text.count(anchor) != 1 or text.count(call) != 1 or 'route_view54.h' in text:
        raise ValueError('native IPv4 FIB boundary anchors differ')
    return text.replace(anchor, anchor+'\n#include "route_view54.h"').replace(call, 'sc_fib4_lookup54(nft_net(pkt),')


def prepare(root, lock):
    p = root/SOURCE; h = root/HEADER
    if lock.get('version') != 1 or lock.get('source') != SOURCE:
        raise ValueError('unsupported IPv4 route source lock')
    if any(q.is_symlink() for q in [p, h, *p.parents]) or not p.is_file() or h.exists():
        raise ValueError('ordinary new route source/header inputs required')
    raw = p.read_bytes(); header = (BASE/'route_view54.h').read_bytes()
    if sha(raw) != lock['source-before-sha256'] or sha(header) != lock['header-sha256']:
        raise ValueError('route source/header preimage differs')
    text = transform(raw.decode())
    if sha(text.encode()) != lock['source-after-sha256']:
        raise ValueError('route source postimage differs')
    p.write_text(text); h.write_bytes(header)
    return {'version': 1, 'source': SOURCE, 'source-before-sha256': sha(raw),
            'source-after-sha256': sha(text.encode()), 'header-sha256': sha(header),
            'entrypoint': '__fib_lookup', 'flags': 'original flags OR FIB_LOOKUP_NOREF',
            'caller-obligation': 'RCU held; borrowed result stays within its read section',
            'whole-flow-result-layout-qualified': False, 'IPv6-consumer-migrated': False,
            'new-module-admission': False, 'hardware-accessed': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, required=True); p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    if a.out.exists(): raise ValueError('preserve existing route receipt')
    a.out.write_text(json.dumps(prepare(a.source, json.loads((BASE/'route-source.lock.json').read_text())), indent=2)+'\n')
