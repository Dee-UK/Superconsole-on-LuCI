#!/usr/bin/env python3
"""Describe one composed source reference; explicitly refuse target admission."""
import argparse
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
sha = lambda b: hashlib.sha256(b).hexdigest()


def check(directory):
    read = lambda name: json.loads((directory/name).read_text())
    fields = read('legacy-nft-device-compiler.json')
    sets = read('legacy-nft-set-compiler.json')
    source = read('device-source.json')
    model = read('set-lifecycle-regression.json')
    if (fields['version'] != 2 or fields['bounded-set-source-composed'] is not True
            or source['preceding-stage-input-count'] != 10
            or fields['device-source-lock-sha256'] != sha((BASE/'device-after-sets.lock.json').read_bytes())
            or sets['source-lock-sha256'] != sha((BASE/'sets-source.lock.json').read_bytes())):
        raise ValueError('complete composed source seals required')
    profiles = {}
    for name in ['retained', 'native']:
        f, s = fields['profiles'][name], sets['profiles'][name]
        owners = f['import-providers']
        if (f['unclosed-imports'] or s['unclosed-imports'] or s['private-state-bytes'] != 104
                or len(f['real-core-members']) != 17 or f['complete-core-native-exports'] != 47
                or len(owners) != 153 or not f['set-provider-sha256']
                or any(v not in ['retained-kernel', 'stock-nfnetlink', 'private-nft-core', 'module-envelope'] for v in owners.values())):
            raise ValueError('native source/compiler/API reference closure differs')
        profiles[name] = {'core-sha256': f['complete-core-object-sha256'],
                          'set-provider-sha256': f['set-provider-sha256'],
                          'type-owner-load-offsets': f['compiled-type-owner-load-offsets'],
                          'provider-counts': {v: list(owners.values()).count(v) for v in sorted(set(owners.values()))}}
    if (model['actual-routine-cases'] != 4096 or model['unsafe-lifecycle-mutations-rejected'] != 6
            or model['sanitizers'] is not False or model['full-fw4-qualified'] is not False
            or len(model['actual-generated-bodies-equal-fixture']) != 4):
        raise ValueError('actual composed-source lifecycle fixture required')
    for receipt in [fields, sets]:
        if receipt['compiler-warning-count'] != 0 or receipt['new-module-admission'] is not False or receipt['full-fw4-qualified'] is not False:
            raise ValueError('source reference must not grant target admission')
    return {'version': 1, 'reference-id': 'mc7510-stock54-nft-source.1',
            'integration-scope': 'source-compiler-only',
            'source-stages': ['module-owned pernet state', 'bounded concatenated interval membership',
                              'allocation-free finalization', 'explicit device type/namespace-owner views'],
            'profiles': profiles, 'private-state-bytes': 104,
            'actual-lifecycle-cases': 4096, 'unsafe-controls-rejected': 6,
            'kernel-image-sha256': fields['kernel-image-sha256'],
            'compiler-source-stage-sha256': fields['device-source-lock-sha256'],
            'firmware-assembly-admitted': False, 'module-envelope-produced': False,
            'new-module-admission': False, 'full-fw4-qualified': False,
            'kernel-replacement': False, 'hardware-accessed': False, 'deployment-authorised': False,
            'remaining': fields['remaining']+['Actual Linux RCU and concurrent packet/set/namespace lifetime',
                                             'Full historical module comparison and positive per-module layout/loader qualification']}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--artifacts', type=Path, required=True); p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    if a.out.exists(): raise ValueError('preserve existing composed source receipt')
    a.out.write_text(json.dumps(check(a.artifacts), indent=2)+'\n')
