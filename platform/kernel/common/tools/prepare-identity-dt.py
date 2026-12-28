#!/usr/bin/env python3
"""Prepare a PRIVATE per-unit DT using native MAC properties; never access hardware."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import shlex
import subprocess
import tempfile

properties = runpy.run_path(str(Path(__file__).with_name('fdt.py')))['properties']
DOMAIN = b'SuperConsole/hardware-identity/v1\0'

def mac(raw):
    if not isinstance(raw, str) or not re.fullmatch(r'(?:[0-9A-Fa-f]{12}|(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2})', raw):
        raise ValueError('invalid MAC representation')
    value = bytes.fromhex(raw.replace(':', ''))
    if not any(value) or value[0] & 1: raise ValueError('invalid unicast identity')
    return value

def factory(text, fields):
    if len(set(fields.values())) != len(fields) or 'bridge' not in fields:
        raise ValueError('invalid factory field mapping')
    reverse = {v: k for k, v in fields.items()}
    result = {}
    for line in text.splitlines():
        parts = shlex.split(line, comments=True)
        if not parts or parts[0] != 'option' or len(parts) < 2 or parts[1] not in reverse: continue
        role = reverse[parts[1]]
        if len(parts) != 3 or role in result: raise ValueError('ambiguous factory record')
        result[role] = mac(parts[2])
    if set(result) != set(fields) or len(set(result.values())) != len(result):
        raise ValueError('missing or duplicate factory identities')
    return result

def allocation(profile, records, before):
    if profile.get('version') != 1 or profile.get('ethernet-policy') != 'domain-separated-local-v1':
        raise ValueError('identity policy not selected')
    result = {}; used = set(records.values())
    for path in profile['ethernet-nodes']:
        if not re.fullmatch(r'/[a-zA-Z0-9,@_+./-]+', path) or '..' in path or path not in before:
            raise ValueError('invalid MAC consumer path')
        if path in result or any(k in before[path] for k in ('nvmem-cells', 'nvmem-cell-names', 'mac-address', 'local-mac-address', 'address')):
            raise ValueError('identity binding already exists')
        digest = bytearray(hashlib.sha256(DOMAIN + records['bridge'] + b'\0' + path.encode('ascii')).digest()[:6])
        digest[0] = (digest[0] | 2) & 0xfe
        value = bytes(digest)
        if value in used: raise ValueError('identity collision; refuse allocation')
        used.add(value); result[path] = value
    if not result: raise ValueError('profile has no physical MACs')
    for role, binding in profile['wireless-nodes'].items():
        path = binding['path']
        if role not in records or path not in before: raise ValueError('unknown radio binding')
        data = before[path].get(binding['property'], b''); offset = binding['mac-offset']
        if type(offset) is not int or offset < 0 or len(data) != binding['size'] or data[offset:offset+6] != records[role]:
            raise ValueError('radio calibration belongs to another allocation')
    return result

def validate(before, after, addresses):
    if set(before) != set(after): raise ValueError('DT nodes changed')
    for path, old in before.items():
        expected = dict(old)
        if path in addresses:
            expected.update({'mac-address': addresses[path], 'local-mac-address': addresses[path]})
        if expected != after[path]: raise ValueError('unrelated DT property changed')

def prepare(dtb, factory_file, profile, dtc, output):
    if output.exists(): raise ValueError('output exists')
    raw = dtb.read_bytes(); before = properties(raw)
    addresses = allocation(profile, factory(factory_file.read_text(), profile['factory-fields']), before)
    with tempfile.TemporaryDirectory() as tmp:
        src, dest = Path(tmp)/'unit.dts', Path(tmp)/'unit.dtb'
        subprocess.run([str(dtc), '-q', '-I', 'dtb', '-O', 'dts', '-o', str(src), str(dtb)], check=True)
        with src.open('a') as stream:
            for path, address in addresses.items():
                data = ' '.join(f'{v:02x}' for v in address)
                stream.write('\n&{' + path + '} { mac-address = [' + data + ']; local-mac-address = [' + data + ']; };\n')
        subprocess.run([str(dtc), '-q', '-I', 'dts', '-O', 'dtb', '-o', str(dest), str(src)], check=True)
        data = dest.read_bytes(); validate(before, properties(data), addresses)
    output.mkdir(mode=0o700)
    (output/'unit-identity.dtb').write_bytes(data); (output/'unit-identity.dtb').chmod(0o600)
    # No addresses or factory credentials in the receipt. Output remains unit-bound.
    receipt = {'identity-contract-version': 1, 'private-unit-artifact': True,
        'input-dtb-sha256': hashlib.sha256(raw).hexdigest(),
        'factory-input-sha256': hashlib.sha256(factory_file.read_bytes()).hexdigest(),
        'profile-sha256': hashlib.sha256(json.dumps(profile, sort_keys=True).encode()).hexdigest(),
        'dtc-sha256': hashlib.sha256(dtc.read_bytes()).hexdigest(),
        'output-dtb-sha256': hashlib.sha256(data).hexdigest(), 'artifact-purpose': 'private software qualification fixture; never common firmware payload',
        'ethernet-origin': 'stable locally administered; NOT an assertion of factory per-port addresses',
        'ethernet-nodes': sorted(addresses), 'wifi-calibration-and-addresses': 'unchanged; match explicit factory role fields',
        'other-dt-properties': 'unchanged', 'hardware-qualified': False, 'deployment-authorised': False}
    (output/'identity.json').write_text(json.dumps(receipt, indent=2)+'\n')
    return receipt

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('dtb', 'factory', 'profile', 'dtc', 'output'): p.add_argument('--'+name, type=Path, required=True)
    a = p.parse_args(); profile = json.loads(a.profile.read_text())['board-contracts']['hardware-identity']
    prepare(a.dtb, a.factory, profile, a.dtc, a.output)
