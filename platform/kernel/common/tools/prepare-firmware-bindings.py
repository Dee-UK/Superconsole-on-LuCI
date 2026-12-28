#!/usr/bin/env python3
"""Apply only declared, known firmware-service booleans to unique DT providers."""
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import tempfile

properties = runpy.run_path(str(Path(__file__).with_name('fdt.py')))['properties']
PROVIDERS = {
    'mediatek,hw-remap-sync': 'mediatek,mddriver',
    'mediatek,linux-owned-policy': 'mediatek,mt6890-dvfsrc',
    'mediatek,short-resource-map': 'mediatek,medmcu',
}


def resolve(before, contract):
    if contract.get('version') != 1:
        raise ValueError('unknown firmware-services contract version')
    rows = contract.get('bindings')
    if not isinstance(rows, list) or len(rows) != len(PROVIDERS):
        raise ValueError('incomplete firmware binding selections')
    nodes = properties(before)
    result = []
    seen = set()
    for row in rows:
        if set(row) != {'compatible', 'property', 'enabled'} or type(row['enabled']) is not bool:
            raise ValueError('invalid firmware selection')
        prop, compatible = row['property'], row['compatible']
        if prop in seen or PROVIDERS.get(prop) != compatible:
            raise ValueError('unknown/duplicate firmware property or provider')
        seen.add(prop)
        matches = [path for path, values in nodes.items()
                   if compatible.encode() in values.get('compatible', b'').split(b'\0')]
        if len(matches) != 1:
            raise ValueError('firmware provider must be unique: ' + compatible)
        path = matches[0]
        if not re.fullmatch(r'/[a-zA-Z0-9_,@.+/\-]+', path):
            raise ValueError('unsafe provider path')
        if prop in nodes[path]:
            raise ValueError('reference already declares firmware selection')
        if row['enabled'] and nodes[path].get('status', b'okay\0') not in (b'okay\0', b'ok\0'):
            raise ValueError('selected firmware provider is disabled')
        result.append(dict(row, node=path))
    return result


def validate(before, after, selections):
    expected = properties(before)
    for row in selections:
        if row['enabled']:
            expected[row['node']][row['property']] = b''
    if properties(after) != expected:
        raise ValueError('firmware binding DT delta differs from declared selections')


def apply(before, contract, dtc):
    selections = resolve(before, contract)
    with tempfile.TemporaryDirectory() as tmp:
        source, original, output = [Path(tmp)/n for n in ('board.dts', 'original.dtb', 'output.dtb')]
        original.write_bytes(before)
        subprocess.run([str(dtc), '-q', '-I', 'dtb', '-O', 'dts', '-o', str(source), str(original)], check=True)
        with source.open('a') as stream:
            for row in selections:
                if row['enabled']:
                    stream.write('\n&{' + row['node'] + '} { ' + row['property'] + '; };\n')
        subprocess.run([str(dtc), '-q', '-I', 'dts', '-O', 'dtb', '-o', str(output), str(source)], check=True)
        after = output.read_bytes()
    validate(before, after, selections)
    return after, {'version': 1, 'bindings': selections,
                   'input-sha256': hashlib.sha256(before).hexdigest(),
                   'output-sha256': hashlib.sha256(after).hexdigest(),
                   'semantic-check': 'only declared provider boolean properties changed',
                   'hardware-qualified': False}


def from_profile(before, profile, dtc):
    raw = Path(profile).read_bytes()
    result, receipt = apply(before, json.loads(raw)['board-contracts']['firmware-services'], dtc)
    receipt['profile-sha256'] = hashlib.sha256(raw).hexdigest()
    return result, receipt
