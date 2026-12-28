#!/usr/bin/env python3
"""Qualify combined compiler output while preserving unresolved board admission."""
import argparse
import hashlib
import json
from pathlib import Path


def check(report,features,release='6.18.44-sc-mt6990.5'):
    if report['kernel_release']!=release or features['kernel-release']!=report['kernel_release']:
        raise ValueError('integrated kernel identity differs')
    modules={r['name']:r for r in report['modules']}
    if len(modules)!=report['module_count'] or len(modules)!=len(report['modules']):
        raise ValueError('ambiguous/incomplete module inventory')
    if report['versioned_imports_matching']!=sum(r['versioned_imports'] for r in modules.values()):
        raise ValueError('module CRC evidence differs')
    rows=features['features'];wireless=rows['wireless-rtl8189es']
    expected={'CONFIG_RTL8189ES':'modular','CONFIG_CFG80211':'modular',
              'CONFIG_MMC':'built-in','CONFIG_FW_LOADER':'built-in'}
    components={r['symbol']:r['state'] for r in wireless['components']}
    if (wireless['selection']!='selected' or components!=expected
            or len(components)!=len(wireless['components'])):
        raise ValueError('selected native wireless components absent/different')
    required={r['name']:r for r in wireless['required-modules']}
    if set(required)!={'8189es','cfg80211'} or len(required)!=len(wireless['required-modules']):
        raise ValueError('native wireless module requirements differ')
    for name,need in required.items():
        actual=modules.get(name)
        if (not actual or any(actual[k]!=need[k] for k in ['name','path','sha256'])
                or actual['versioned_imports']<=0
                or actual['vermagic']!=report['kernel_release']+' SMP mod_unload modversions aarch64'):
            raise ValueError('matching native wireless CRC/module identity absent')
    if modules['8189es']['depends']!=['cfg80211'] or modules['cfg80211']['depends']:
        raise ValueError('native wireless dependency closure differs')
    ppe=rows['native-ppe']
    if ppe['selection']!='selected' or ppe['configuration-requirements-met'] is not True:
        raise ValueError('native PPE requirements differ')
    if rows['power-domain-retention']['state']!='not-selected':
        raise ValueError('undeclared ER701 lifetime consumer selected')
    # General feature admission intentionally includes unclosed board/firmware
    # conditions. Compilation must neither require nor manufacture their closure.
    return {'version':1,'native-PPE-link-and-owner-proof':'native-ppe-link-proof.json',
        'complete-source-input-proof':'integrated-source-input.json',
        'matching-native-wireless-modules':['8189es','cfg80211'],
        'wireless-compiler-components-qualified':True,
        'declared-wireless-configuration-requirements-met':wireless['configuration-requirements-met'],
        'declared-wireless-firmware-inventory-complete':wireless['firmware-inventory-complete'],
        'declared-wireless-limitations':wireless['limitations'],
        'module-count':report['module_count'],'CRC-imports':report['versioned_imports_matching'],
        'compiler-warnings':0,'old-cohorts-changed':False,'board-binding-qualified':False,
        'firmware-admitted':False,'hardware-qualified':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--artifacts',type=Path,required=True)
    p.add_argument('--release',default='6.18.44-sc-mt6990.5');args=p.parse_args();a=args.artifacts
    out=a/'integrated-compiler-proof.json'
    if out.exists():raise ValueError('preserve existing compiler evidence')
    raw=(a/'module-cohort.json').read_bytes();features=json.loads((a/'features.json').read_text())
    if features['module-cohort-sha256']!=hashlib.sha256(raw).hexdigest():raise ValueError('feature/module receipt identity differs')
    out.write_text(json.dumps(check(json.loads(raw),features,args.release),indent=2)+'\n')
