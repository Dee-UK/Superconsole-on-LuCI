#!/usr/bin/env python3
"""Apply a pinned declarative board-property contract offline; never deploy."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import struct
import subprocess
import tempfile

properties = runpy.run_path(str(Path(__file__).with_name('fdt.py')))['properties']

def reservations(raw):
    offset = struct.unpack_from('>I', raw, 16)[0]
    start = offset
    if offset < 40 or offset % 8:
        raise ValueError('invalid DT reservation offset')
    while offset + 16 <= len(raw):
        if raw[offset:offset+16] == bytes(16):
            return raw[start:offset+16]
        offset += 16
    raise ValueError('unterminated DT reservations')

def key(row, value):
    if set(row) != ({'node', 'property', 'value-hex'} if value else {'node', 'property'}):
        raise ValueError('invalid board-property record')
    node, name = row['node'], row['property']
    if (not isinstance(node, str) or not re.fullmatch(r'/(?:[A-Za-z0-9_@,+.\-]+(?:/[A-Za-z0-9_@,+.\-]+)*)?', node)
            or any(part in ('.', '..') for part in node.split('/'))
            or not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_#,+?.\-]+', name)):
        raise ValueError('invalid board-property name')
    if value and (not isinstance(row['value-hex'], str) or not re.fullmatch(r'(?:[0-9a-f]{2})*', row['value-hex'])):
        raise ValueError('invalid board-property bytes')
    return node, name

def validate_cooling_trips(tree):
    """A standard cooling map must reference a trip in its own thermal zone."""
    for node, values in tree.items():
        if not node.startswith('/thermal-zones/') or '/cooling-maps/' not in node:
            continue
        zone, leaf = node.split('/cooling-maps/', 1)
        if '/' in leaf or values.get('status') == b'disabled\0':
            continue
        trip = values.get('trip')
        targets = [path for path, props in tree.items()
                   if trip is not None and props.get('phandle') == trip]
        if (trip is None or len(trip) != 4 or len(targets) != 1
                or not targets[0].startswith(zone + '/trips/')):
            raise ValueError('cooling map does not reference its own zone trip: ' + node)

def expected(raw, contract):
    fields = {'version', 'input-sha256', 'require', 'delete', 'set', 'forbid-embedded-unit-identity'}
    version = contract.get('version')
    if version in (2, 3):
        fields.add('create-nodes')
    if (set(contract) != fields
            or type(version) is not int or version not in (1, 2, 3)
            or contract['forbid-embedded-unit-identity'] is not True
            or contract['input-sha256'] != hashlib.sha256(raw).hexdigest()):
        raise ValueError('board input or contract differs')
    result = properties(raw)
    for name in ('require', 'delete', 'set'):
        if not isinstance(contract[name], list):
            raise ValueError('invalid board-property list')
    seen = set()
    for row in contract['require']:
        node, name = key(row, True)
        if (node, name) in seen or result.get(node, {}).get(name) != bytes.fromhex(row['value-hex']):
            raise ValueError('board requirement differs or repeats')
        seen.add((node, name))
    changed = set()
    for operation in ('delete', 'set'):
        for row in contract[operation]:
            node, name = key(row, operation == 'set')
            if node not in result or (node, name) in changed:
                raise ValueError('unknown board node or repeated mutation')
            changed.add((node, name))
            if operation == 'delete':
                if name not in result[node]:
                    raise ValueError('board deletion preimage absent')
                del result[node][name]
            else:
                result[node][name] = bytes.fromhex(row['value-hex'])
    # V2 adds explicit leaves; V3 also permits explicitly ordered new parents.
    # No version invents an implicit parent or mutates undeclared properties.
    creates = contract.get('create-nodes', [])
    if not isinstance(creates, list):
        raise ValueError('invalid board node creation list')
    original_nodes = set(result)
    for row in creates:
        if (set(row) != {'node', 'properties'} or not isinstance(row['properties'], list)
                or (not row['properties'] and version != 3)):
            raise ValueError('invalid board node creation')
        node = row['node']
        if not row['properties']:
            key({'node':node,'property':'status','value-hex':''}, True)
        values = {}
        for prop in row['properties']:
            if set(prop) != {'property', 'value-hex'}:
                raise ValueError('invalid created board property')
            _, name = key({'node': node, **prop}, True)
            if name in values:
                raise ValueError('duplicate created board property')
            values[name] = bytes.fromhex(prop['value-hex'])
        parent = node.rsplit('/', 1)[0] or '/'
        parents = result if version == 3 else original_nodes
        if node == '/' or node in result or parent not in parents:
            raise ValueError('created board leaf exists or parent absent')
        result[node] = values
    for node, values in result.items():
        if (any(name in values for name in ('mac-address', 'local-mac-address', 'serial-number', 'mediatek,eeprom-data'))
                or len(values.get('address', b'')) == 6
                or any(re.search(rb'(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}', value) for value in values.values())):
            raise ValueError('embedded unit identity remains: ' + node)
    validate_cooling_trips(result)
    return result

def apply(raw, contract, dtc):
    wanted = expected(raw, contract)
    reserve = reservations(raw)
    with tempfile.TemporaryDirectory(prefix='sc-board-dt-') as temporary:
        root = Path(temporary)
        original, source, output = [root / name for name in ('input.dtb', 'board.dts', 'output.dtb')]
        original.write_bytes(raw)
        subprocess.run([str(dtc), '-q', '-I', 'dtb', '-O', 'dts', '-o', str(source), str(original)], check=True)
        with source.open('a') as stream:
            for operation in ('delete', 'set'):
                for row in contract[operation]:
                    if operation == 'delete':
                        statement = '/delete-property/ ' + row['property'] + ';'
                    else:
                        data = ' '.join(row['value-hex'][i:i+2] for i in range(0, len(row['value-hex']), 2))
                        statement = row['property'] + ' = [' + data + '];'
                    stream.write('\n&{' + row['node'] + '} { ' + statement + ' };\n')
            for row in contract.get('create-nodes', []):
                parent, name = row['node'].rsplit('/', 1)
                stream.write('\n&{' + (parent or '/') + '} { ' + name + ' {\n')
                for prop in row['properties']:
                    data = ' '.join(prop['value-hex'][i:i+2] for i in range(0, len(prop['value-hex']), 2))
                    stream.write(prop['property'] + ' = [' + data + '];\n')
                stream.write('}; };\n')
        subprocess.run([str(dtc), '-q', '-I', 'dts', '-O', 'dtb', '-o', str(output), str(source)], check=True)
        result = output.read_bytes()
    if properties(result) != wanted or reservations(result) != reserve:
        raise ValueError('unrelated board properties or memory reservations changed')
    return result

def prepare(board, contract_path, dtc, output):
    if output.exists() or output.is_symlink():
        raise ValueError('board output exists')
    raw, contract_raw = board.read_bytes(), contract_path.read_bytes()
    contract = json.loads(contract_raw)
    result = apply(raw, contract, dtc)
    if board.read_bytes() != raw:
        raise ValueError('board source changed during preparation')
    output.mkdir(mode=0o700)
    (output / 'kernel-native-board.dtb').write_bytes(result)
    receipt = {'version': 1, 'input-sha256': hashlib.sha256(raw).hexdigest(),
               'contract-sha256': hashlib.sha256(contract_raw).hexdigest(),
               'dtc-sha256': hashlib.sha256(dtc.read_bytes()).hexdigest(),
               'output-sha256': hashlib.sha256(result).hexdigest(),
               'semantic-check': 'Only declarative property operations; all other properties, nodes and reservation entries preserved',
               'embedded-unit-macs-serials-eeprom': False,
               'firmware-ready': False, 'hardware-qualified': False, 'deployment-authorised': False}
    if contract['version'] == 2:
        receipt.update({'version': 2, 'created-leaf-nodes': [r['node'] for r in contract['create-nodes']],
                        'semantic-check': 'Only declared property operations and new leaf nodes; all other nodes, properties and memory reservations preserved'})
    (output / 'native-board-dt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    return receipt

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('board', 'contract', 'dtc', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.board, args.contract, args.dtc, args.output)))
