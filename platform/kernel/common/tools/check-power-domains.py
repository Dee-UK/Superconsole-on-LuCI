#!/usr/bin/env python3
"""Validate declarative board power links against the actual native binding."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import struct

properties = runpy.run_path(str(Path(__file__).with_name('fdt.py')))['properties']
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def cells(raw):
    if not isinstance(raw, bytes) or len(raw) % 4:
        raise ValueError('malformed power-domain cells')
    return list(struct.unpack('>' + str(len(raw) // 4) + 'I', raw))


def available(tree, path):
    while path:
        if tree.get(path, {}).get('status', b'okay\0') not in (b'okay\0', b'ok\0'):
            return False
        path = path.rsplit('/', 1)[0]
    return True


def verify(tree, binding, contract):
    if (set(contract) != {'version', 'binding-sha256', 'provider', 'links'} or
            type(contract['version']) is not int or contract['version'] != 1 or
            sha(binding) != contract['binding-sha256']):
        raise ValueError('power binding source/contract differs')
    provider = contract['provider']
    if set(provider) != {'node', 'compatible'} or provider['node'] not in tree:
        raise ValueError('power provider missing')
    node = tree[provider['node']]
    if (provider['compatible'].encode() not in node.get('compatible', b'').split(b'\0') or
            cells(node.get('#power-domain-cells', b'')) != [1] or
            not available(tree, provider['node'])):
        raise ValueError('power provider type/shape/availability differs')
    handles = {}
    for path, row in tree.items():
        if 'phandle' not in row:
            continue
        value = cells(row['phandle'])
        if len(value) != 1 or not value[0] or value[0] in handles:
            raise ValueError('invalid or ambiguous provider phandle')
        handles[value[0]] = path
    if 'phandle' not in node:
        raise ValueError('power provider phandle absent')
    definitions = {}
    for name, value in re.findall(rb'^\s*#define\s+([A-Z][A-Z0-9_]+)\s+(0x[0-9a-fA-F]+|[0-9]+)\s*(?:/\*.*)?$', binding, re.M):
        key = name.decode()
        if key in definitions:
            raise ValueError('ambiguous binding symbol')
        definitions[key] = int(value, 0)
    links = contract['links']
    if not isinstance(links, list) or not links:
        raise ValueError('power links absent')
    seen, checked = set(), []
    for link in links:
        if set(link) != {'node', 'compatible', 'domain-symbol'} or link['node'] in seen:
            raise ValueError('invalid or duplicate power link')
        seen.add(link['node'])
        if link['domain-symbol'] not in definitions:
            raise ValueError('unknown native power domain symbol')
        row = tree.get(link['node'], {})
        if (not available(tree, link['node']) or
                link['compatible'].encode() not in row.get('compatible', b'').split(b'\0')):
            raise ValueError('power consumer type/availability differs: ' + link['node'])
        args = cells(row.get('power-domains', b''))
        if (len(args) != 2 or handles.get(args[0]) != provider['node'] or
                args[1] != definitions[link['domain-symbol']]):
            raise ValueError('power domain mismatch: ' + link['node'])
        checked.append({'node': link['node'], 'domain-symbol': link['domain-symbol'], 'domain-index': args[1]})
    return checked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('dtb', 'binding', 'contract', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    raw, header, contract_raw = args.dtb.read_bytes(), args.binding.read_bytes(), args.contract.read_bytes()
    links = verify(properties(raw), header, json.loads(contract_raw))
    receipt = {'version': 1, 'dtb-sha256': sha(raw), 'binding-sha256': sha(header),
               'contract-sha256': sha(contract_raw), 'checked-links': links,
               'native-binding-links-qualified': True, 'hardware-qualified': False}
    with args.output.open('x') as out:
        json.dump(receipt, out, indent=2)
        out.write('\n')
    print('PASS', len(links), 'native binding power links; no hardware operation')


if __name__ == '__main__':
    main()
