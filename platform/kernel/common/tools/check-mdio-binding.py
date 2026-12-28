#!/usr/bin/env python3
"""Check declared MDIO transport against final DT and linked provider prerequisites."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import struct

BASE = Path(__file__).resolve().parent
properties = runpy.run_path(str(BASE / 'fdt.py'))['properties']
settings = runpy.run_path(str(BASE / 'feature-manifest.py'))['settings']


def check(tree, contract, config, symbols):
    if set(contract) != {'version','mac','phy','interface','address','transport','required-config','required-symbols'} or contract['version'] != 1:
        raise ValueError('invalid native MDIO binding contract')
    mac, phy = contract['mac'], contract['phy']
    if mac not in tree or phy not in tree or contract['transport'] not in ('c22','c45'):
        raise ValueError('native MAC/PHY binding absent')
    for node in [mac, phy]:
        while node:
            if tree.get(node, {}).get('status', b'okay\0') not in (b'okay\0', b'ok\0'):
                raise ValueError('native MAC/PHY disabled')
            node = node.rsplit('/', 1)[0]
    m, p = tree[mac], tree[phy]
    if not p.get('phandle') or m.get('phy-handle') != p['phandle']:
        raise ValueError('native PHY handle differs')
    if m.get('phy-mode') != (contract['interface']+'\0').encode():
        raise ValueError('native MAC interface differs')
    if type(contract['address']) is not int or not 0 <= contract['address'] < 32 or p.get('reg') != struct.pack('>I',contract['address']):
        raise ValueError('native MDIO address differs')
    compatible = p.get('compatible', b'').split(b'\0')[:-1]
    c45 = b'ethernet-phy-ieee802.3-c45'
    if contract['transport'] == 'c45' and compatible != [c45]:
        raise ValueError('native C45 discovery required; fixed-ID C22 does not select the C45 provider')
    if contract['transport'] == 'c22' and c45 in compatible:
        raise ValueError('native C22 transport differs')
    for key, value in contract['required-config'].items():
        if config.get(key, 'n') != value:
            raise ValueError('native PHY configuration missing: '+key)
    linked = {line.split()[-1] for line in symbols.splitlines() if len(line.split()) == 3}
    if not contract['required-symbols'] or any(name not in linked for name in contract['required-symbols']):
        raise ValueError('native PHY provider prerequisites not linked')
    return {'version':1,'mac':mac,'phy':phy,'interface':contract['interface'],
            'transport':contract['transport'],'mdio-address':contract['address'],
            'linked-provider-prerequisites':contract['required-symbols'],
            'scope':'Declared transport/topology and compiled prerequisites; actual MDIO IDs, driver selection and advertisement require hardware',
            'runtime-binding-proven':False,'hardware-qualified':False}


if __name__ == '__main__':
    a = argparse.ArgumentParser(description=__doc__)
    for n in ['dtb','contract','config','system-map','out']:
        a.add_argument('--'+n,type=Path,required=True)
    args = a.parse_args()
    if args.out.exists(): raise ValueError('preserve native MDIO receipt')
    raw = args.dtb.read_bytes()
    result = check(properties(raw),json.loads(args.contract.read_text()),settings(args.config),args.system_map.read_text())
    result.update({'dtb-sha256':hashlib.sha256(raw).hexdigest(),
                   'contract-sha256':hashlib.sha256(args.contract.read_bytes()).hexdigest(),
                   'config-sha256':hashlib.sha256(args.config.read_bytes()).hexdigest(),
                   'system-map-sha256':hashlib.sha256(args.system_map.read_bytes()).hexdigest()})
    args.out.write_text(json.dumps(result,indent=2)+'\n')
