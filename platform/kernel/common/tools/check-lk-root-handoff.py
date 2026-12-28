#!/usr/bin/env python3
"""Offline admission of a declarative LK exact-root substitution input, not a boot."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy

BASE = Path(__file__).resolve().parent
properties = runpy.run_path(str(BASE / 'fdt.py'))['properties']
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def validate(contract):
    if (set(contract) != {'version', 'strategy', 'root-seed', 'filesystem', 'required-arguments',
            'forbidden-argument-prefixes', 'slots', 'kernel-config', 'native-header', 'qualification'}
            or type(contract['version']) is not int or contract['version'] != 1
            or contract['strategy'] != 'lk-exact-root-substitution'
            or not isinstance(contract['root-seed'], str)
            or not re.fullmatch(r'/dev/[A-Za-z0-9_/-]+', contract['root-seed'])
            or not re.fullmatch(r'[a-z0-9]+', contract['filesystem'])):
        raise ValueError('invalid LK root contract')
    if contract['qualification'] != {'firmware-admitted': False, 'matching-live-lk-binary-proven': False}:
        raise ValueError('SDK root proof cannot admit firmware or a matching live LK')
    for key in ['required-arguments', 'forbidden-argument-prefixes']:
        values = contract[key]
        if (not isinstance(values, list) or not values or len(set(values)) != len(values)
                or any(not isinstance(v, str) or not re.fullmatch(r'[A-Za-z0-9_.,:/=+-]+', v) for v in values)):
            raise ValueError('invalid LK argument contract')
    if not {'rootwait', 'ro', 'rootfstype=' + contract['filesystem']}.issubset(contract['required-arguments']):
        raise ValueError('read-only root filesystem/wait requirements absent')
    symbols = contract['kernel-config']
    if not isinstance(symbols, list) or not symbols or len(set(symbols)) != len(symbols) or any(
            not re.fullmatch(r'CONFIG_[A-Z0-9_]+', s) for s in symbols):
        raise ValueError('invalid native built-in storage requirements')
    slots = contract['slots']
    if set(slots) != {'a', 'b'}:
        raise ValueError('two explicit native slots required')
    identities = []
    for name, slot in slots.items():
        if (set(slot) != {'root-device', 'partitions'} or not re.fullmatch(r'/dev/[A-Za-z0-9_/-]+', slot['root-device'])
                or slot['root-device'] == contract['root-seed']
                or set(slot['partitions']) != {'boot', 'root', 'signature'}):
            raise ValueError('invalid native slot')
        for role, part in slot['partitions'].items():
            if (set(part) != {'label', 'device', 'bytes'}
                    or not re.fullmatch(r'[A-Za-z0-9_.-]+', part['label'])
                    or not part['label'].endswith('_' + name)
                    or not re.fullmatch(r'/dev/[A-Za-z0-9_/-]+', part['device'])
                    or type(part['bytes']) is not int or part['bytes'] <= 0 or part['bytes'] % 512):
                raise ValueError('invalid native partition identity/size')
            identities.append((part['label'], part['device']))
        if slot['partitions']['root']['device'] != slot['root-device']:
            raise ValueError('slot root device differs from native partition')
    if len({n for n, _ in identities}) != 6 or len({n for _, n in identities}) != 6:
        raise ValueError('ambiguous native slot partition identity')
    header = contract['native-header']
    if set(header) != {'sha256', 'seed-symbol', 'slot-symbols'} or not re.fullmatch(r'[0-9a-f]{64}', header['sha256']):
        raise ValueError('invalid native source header pin')
    if set(header['slot-symbols']) != {'a', 'b'} or any(not re.fullmatch(r'[A-Z0-9_]+', s)
            for s in [header['seed-symbol'], *header['slot-symbols'].values()]):
        raise ValueError('invalid native header symbols')


def header_check(raw, contract):
    validate(contract)
    if sha(raw) != contract['native-header']['sha256']:
        raise ValueError('native LK board header changed')
    values = {}
    for symbol, path in [(contract['native-header']['seed-symbol'], contract['root-seed']),
            *[(s, contract['slots'][slot]['root-device']) for slot, s in contract['native-header']['slot-symbols'].items()]]:
        matches = re.findall(rb'(?m)^#define\s+' + re.escape(symbol.encode()) + rb'\s+"([^"]+)"\s*$', raw)
        if matches != [('root=' + path).encode()]:
            raise ValueError('declared root differs from pinned native header')
        values[symbol] = path
    return values


def inspect(tree, config, inventory, contract):
    validate(contract)
    chosen = tree.get('/chosen', {})
    def string(raw):
        if not isinstance(raw, bytes) or not raw.endswith(b'\0') or b'\0' in raw[:-1]:
            raise ValueError('one terminated native command line required')
        return raw[:-1].decode('ascii')
    if any(chosen.get(k, b'\0') != b'\0' for k in ['bootargs-append', 'bootargs_ext']):
        raise ValueError('undeclared secondary boot arguments')
    text = string(chosen.get('bootargs'))
    tokens = text.split()
    if (not tokens or len(tokens) != len(set(tokens)) or any('"' in t or "'" in t for t in tokens)
            or [t for t in tokens if t.startswith('root=')] != ['root=' + contract['root-seed']]
            or any(t.startswith('rootfstype=') and t != 'rootfstype=' + contract['filesystem'] for t in tokens)
            or 'rw' in tokens
            or not set(contract['required-arguments']).issubset(tokens)
            or any(t.startswith(prefix) for t in tokens for prefix in contract['forbidden-argument-prefixes'])):
        raise ValueError('native LK seed/read-only root contract not satisfied')
    for symbol in contract['kernel-config']:
        if config.get(symbol) != 'y':
            raise ValueError('required early storage/filesystem dependency is not built in: ' + symbol)
    if config.get('CONFIG_CMDLINE_FORCE', 'n') != 'n':
        raise ValueError('kernel must retain the bootloader command line')
    expected = [p for s in contract['slots'].values() for p in s['partitions'].values()]
    if not isinstance(inventory, list) or any(not isinstance(p, dict) or set(p) != {'label', 'device', 'bytes'} for p in inventory):
        raise ValueError('invalid native partition inventory')
    if len({p['label'] for p in inventory}) != len(inventory) or len({p['device'] for p in inventory}) != len(inventory):
        raise ValueError('ambiguous observed partition inventory')
    for part in expected:
        if inventory.count(part) != 1:
            raise ValueError('observed native partition mapping/size differs')
    return {'version': 1, 'strategy': contract['strategy'], 'root-seed-present': True,
        'early-kernel-storage-requirements-built-in': True, 'native-partition-mappings-checked': 6,
        'slot-root-selectors': {slot: s['root-device'] for slot, s in contract['slots'].items()},
        'source-derived-input-qualified': True, 'matching-live-lk-binary-proven': False,
        'firmware-admitted': False, 'hardware-qualified': False, 'deployment-authorised': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ['dtb', 'config', 'inventory', 'contract', 'lk-board-header', 'out']:
        p.add_argument('--' + name, type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        raise ValueError('preserve existing handoff evidence')
    c = json.loads(a.contract.read_text()); header_check(a.lk_board_header.read_bytes(), c)
    config = {}
    for line in a.config.read_text().splitlines():
        if line.startswith('CONFIG_') and '=' in line:
            k,v=line.split('=',1)
            if k in config:raise ValueError('duplicate kernel configuration symbol')
            config[k]=v
    result = inspect(properties(a.dtb.read_bytes()), config, json.loads(a.inventory.read_text()), c)
    result.update({'dtb-sha256':sha(a.dtb.read_bytes()),'config-sha256':sha(a.config.read_bytes()),
        'inventory-sha256':sha(a.inventory.read_bytes()),'contract-sha256':sha(a.contract.read_bytes()),'native-header-sha256':sha(a.lk_board_header.read_bytes())})
    a.out.write_text(json.dumps(result,indent=2)+'\n')
