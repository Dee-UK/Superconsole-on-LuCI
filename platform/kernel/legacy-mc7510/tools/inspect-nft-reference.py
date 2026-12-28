#!/usr/bin/env python3
"""Corroborate exact historical nft core/provider imports, without code execution."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

BASE=Path(__file__).resolve().parents[1]
COMMON=BASE.parent/'common'
MODULE=runpy.run_path(str(COMMON/'tools/verify-cohort.py'))
EXPORTS=runpy.run_path(str(COMMON/'tools/module-exports.py'))
KERNEL=runpy.run_path(str(BASE/'tools/inspect-exports.py'))
sha=lambda raw:hashlib.sha256(raw).hexdigest()


def resolve(names,kernel,provider):
    rows={}
    for name in sorted(names):
        native=kernel[name]
        if native['status']=='native-export-observed':rows[name]={'owner':'retained-kernel','witness':native}
        elif name in provider:rows[name]={'owner':'stock-nfnetlink','witness':provider[name]}
        else:rows[name]={'owner':'not-observed','meaning':'No positive witness in this scoped reference; not a universal unsupported claim'}
    return rows


def inspect(image,core,provider,lock):
    if lock.get('version')!=1:raise ValueError('unsupported legacy nft reference lock')
    if sha(image)!=lock['kernel-image-sha256']:raise ValueError('wrong retained kernel reference')
    modules={};metadata={}
    for role,raw in [('core',core),('provider',provider)]:
        spec=lock[role]
        if sha(raw)!=spec['sha256'] or ('bytes' in spec and len(raw)!=spec['bytes']):raise ValueError('wrong exact module reference: '+role)
        strong,weak,info=MODULE['unversioned_module'](raw)
        if (weak or info.get('name')!=[spec['name']] or info.get('vermagic')!=[lock['vermagic']]
                or info.get('depends')!=[spec['depends']] or info.get('license')!=['GPL']):
            raise ValueError('retained module identity/import mode differs: '+role)
        modules[role]=strong;metadata[role]=info
    provided=EXPORTS['exports'](provider)
    native=KERNEL['inspect'](image,sorted(modules['core']|modules['provider']|set(provided)))
    if any(native['selected-api'][name]['status']=='native-export-observed' for name in provided):
        raise ValueError('ambiguous kernel/provider export ownership')
    core_links=resolve(modules['core'],native['selected-api'],provided)
    provider_links=resolve(modules['provider'],native['selected-api'],{})
    complete=all(r['owner']!='not-observed' for rows in [core_links,provider_links] for r in rows.values())
    return {'version':1,'scope':'Read-only exact historical legacy nft core/provider link-reference facts',
        'kernel-image-sha256':sha(image),'embedded-config-sha256':native['embedded-config-sha256'],
        'core-sha256':sha(core),'provider-sha256':sha(provider),'module-metadata':metadata,
        'core-strong-imports':len(modules['core']),'provider-strong-imports':len(modules['provider']),
        'provider-native-exports':provided,'core-import-resolution':core_links,'provider-import-resolution':provider_links,
        'complete-symbol-reference-closure':complete,'symbol-crc-validations':0,
        'historical-acceptance':lock['core']['historical-acceptance'],
        'additional-C-type-layout-qualification-claimed':False,'new-module-admission':False,
        'packet-filtering-or-NAT-qualified':False,'full-fw4-qualified':False,'kernel-handover-qualified':False,
        'hardware-contacted':False,'deployment-authorised':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ['image','core','provider','out']:p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args()
    if a.out.exists():raise ValueError('preserve existing reference evidence')
    result=inspect(a.image.read_bytes(),a.core.read_bytes(),a.provider.read_bytes(),json.loads((BASE/'nft-reference.lock.json').read_text()))
    a.out.write_text(json.dumps(result,indent=2)+'\n')
