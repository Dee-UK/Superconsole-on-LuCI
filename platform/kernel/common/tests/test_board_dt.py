#!/usr/bin/env python3
"""Board transformation admission, identity removal and preservation boundaries."""
import copy
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest

api = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'tools/prepare-board-dt.py'))

class BoardContract(unittest.TestCase):
    def test_cooling_maps_reference_trips_in_the_same_zone(self):
        tree = {'/fan': {'phandle': bytes.fromhex('00000001')},
                '/thermal-zones/board/trips/medium': {'phandle': bytes.fromhex('00000002')},
                '/thermal-zones/other/trips/full': {'phandle': bytes.fromhex('00000003')},
                '/thermal-zones/board/cooling-maps/fan': {'trip': bytes.fromhex('00000002')}}
        api['validate_cooling_trips'](tree)
        for wrong in (None, b'', bytes.fromhex('00000001'), bytes.fromhex('00000003'), bytes.fromhex('00000004')):
            bad = copy.deepcopy(tree)
            if wrong is None:
                del bad['/thermal-zones/board/cooling-maps/fan']['trip']
            else:
                bad['/thermal-zones/board/cooling-maps/fan']['trip'] = wrong
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                api['validate_cooling_trips'](bad)

    def test_e5_corrective_maps_bind_the_declared_temperature(self):
        base = Path(__file__).resolve().parents[2] / 'mt6890/dts'
        def nodes(name):
            c = json.loads((base / name).read_text())
            return {row['node']: {p['property']: bytes.fromhex(p['value-hex']) for p in row['properties']}
                    for row in c['create-nodes']}
        for name in ('e5-combined-board.contract.json', 'e5-native-cooling-board.contract.json'):
            corrected = nodes(name)
            api['validate_cooling_trips'](corrected)
            maps = [(node, props) for node, props in corrected.items() if '/cooling-maps/fan-' in node]
            self.assertEqual(len(maps), 10)
            for node, props in maps:
                trip = corrected[node.replace('/cooling-maps/', '/trips/')]
                self.assertEqual(props['trip'], trip['phandle'])
                self.assertEqual(int.from_bytes(trip['temperature'], 'big'), 55000 if node.endswith('medium') else 65000)
            # Recreate the exact off-by-one defect observed in the frozen DT.
            # Its immutable cohort/source archive remains the historical record.
            original = copy.deepcopy(corrected)
            original['/fan'] = {'phandle': bytes.fromhex('000000cd')}
            for node, _ in maps:
                original[node]['trip'] = (int.from_bytes(original[node]['trip'], 'big') - 1).to_bytes(4, 'big')
            with self.assertRaises(ValueError):
                api['validate_cooling_trips'](original)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='sc-dt-contract-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.dtc = Path(os.environ.get('SC_DTC') or shutil.which('dtc') or '')
        if not self.dtc.is_file():
            self.skipTest('existing native DTC is required')
        source = self.root / 'input.dts'
        source.write_text('''/dts-v1/;
/memreserve/ 0x90000000 0x100000;
/ { compatible = "test,synthetic"; #address-cells = <1>; #size-cells = <1>;
    memory@40000000 { reg = <0x40000000 0x10000000>; };
    mac { local-mac-address = [02 00 00 00 00 01]; keep = <123>; };
    display { compatible = "test,legacy-display"; };
};
''')
        self.board = self.root / 'input.dtb'
        subprocess.run([str(self.dtc), '-q', '-I', 'dts', '-O', 'dtb', '-o', str(self.board), str(source)], check=True)
        self.raw = self.board.read_bytes()
        self.contract = {'version': 1, 'input-sha256': hashlib.sha256(self.raw).hexdigest(),
                         'require': [{'node': '/mac', 'property': 'keep', 'value-hex': '0000007b'}],
                         'delete': [{'node': '/mac', 'property': 'local-mac-address'}],
                         'set': [{'node': '/display', 'property': 'compatible', 'value-hex': b'test,native-display\0'.hex()}],
                         'forbid-embedded-unit-identity': True}

    def test_actual_dtc_preserves_properties_reservations_and_input(self):
        result = api['apply'](self.raw, self.contract, self.dtc)
        self.assertEqual(api['properties'](result), api['expected'](self.raw, self.contract))
        self.assertEqual(api['reservations'](result), api['reservations'](self.raw))
        self.assertEqual(self.board.read_bytes(), self.raw)

    def test_tampered_input_and_contract_refused_before_output(self):
        cases = []
        for name, value in [('version', True), ('version', 2), ('input-sha256', '0'*64), ('forbid-embedded-unit-identity', False)]:
            c = copy.deepcopy(self.contract); c[name] = value; cases.append(c)
        c = copy.deepcopy(self.contract); c['unknown'] = 1; cases.append(c)
        c = copy.deepcopy(self.contract); c['require'][0]['value-hex'] = '0000007c'; cases.append(c)
        c = copy.deepcopy(self.contract); c['delete'] = []; cases.append(c)
        for c in cases:
            with self.subTest(contract=c):
                path = self.root / 'contract.json'; path.write_text(json.dumps(c))
                with self.assertRaises(ValueError):
                    api['prepare'](self.board, path, self.dtc, self.root / 'output')
                self.assertFalse((self.root / 'output').exists())
                self.assertEqual(self.board.read_bytes(), self.raw)

    def test_duplicate_missing_and_unsafe_operations_refused(self):
        cases = []
        for field in ('require', 'delete', 'set'):
            c = copy.deepcopy(self.contract); c[field].append(copy.deepcopy(c[field][0])); cases.append(c)
        for field, key, value in [('set', 'node', '/missing'), ('set', 'node', '/display/../mac'),
                                  ('set', 'node', '/display} { bad'), ('set', 'property', 'bad;'),
                                  ('set', 'value-hex', '0'), ('set', 'value-hex', '00;'),
                                  ('delete', 'property', 'missing')]:
            c = copy.deepcopy(self.contract); c[field][0][key] = value; cases.append(c)
        for c in cases:
            with self.subTest(contract=c), self.assertRaises(ValueError):
                api['expected'](self.raw, c)

    def test_reintroduced_identity_refused(self):
        for name, raw in [('mac-address', bytes.fromhex('020000000002')),
                          ('serial-number', b'synthetic\0'), ('address', bytes(6)),
                          ('diagnostic', b':'.join([b'02'] + [b'00']*4 + [b'01']) + b'\0')]:
            c = copy.deepcopy(self.contract)
            c['set'].append({'node': '/mac', 'property': name, 'value-hex': raw.hex()})
            with self.subTest(name=name), self.assertRaises(ValueError):
                api['expected'](self.raw, c)

    def test_existing_output_refused(self):
        contract = self.root / 'contract.json'; contract.write_text(json.dumps(self.contract))
        output = self.root / 'output'; output.mkdir(); (output / 'preserve').write_text('original')
        with self.assertRaises(ValueError):
            api['prepare'](self.board, contract, self.dtc, output)
        self.assertEqual((output / 'preserve').read_text(), 'original')

    def test_v2_leaf_creation_preserves_existing_tree_and_reservations(self):
        c = copy.deepcopy(self.contract)
        c.update({'version': 2, 'create-nodes': [{'node': '/power-helper', 'properties': [
            {'property': 'compatible', 'value-hex': b'test,power-helper\0'.hex()},
            {'property': 'power-domains', 'value-hex': '0000002a0000000a'}]}]})
        result = api['apply'](self.raw, c, self.dtc)
        self.assertEqual(api['properties'](result), api['expected'](self.raw, c))
        self.assertEqual(api['reservations'](result), api['reservations'](self.raw))
        self.assertEqual(self.board.read_bytes(), self.raw)

    def test_v2_refuses_existing_missing_parent_duplicate_unsafe_and_identity(self):
        for change in ['existing', 'parent', 'duplicate', 'unsafe', 'identity', 'nested']:
            c = copy.deepcopy(self.contract)
            c.update({'version': 2, 'create-nodes': [{'node': '/new', 'properties': [
                {'property': 'compatible', 'value-hex': b'test,new\0'.hex()}]}]})
            row = c['create-nodes'][0]
            if change == 'existing': row['node'] = '/display'
            elif change == 'parent': row['node'] = '/absent/child'
            elif change == 'duplicate': row['properties'] *= 2
            elif change == 'unsafe': row['node'] = '/new} ; /bad'
            elif change == 'identity': row['properties'].append({'property': 'serial-number', 'value-hex': '0100'})
            else: c['create-nodes'].append({'node': '/new/child', 'properties': copy.deepcopy(row['properties'])})
            with self.subTest(change=change), self.assertRaises(ValueError):
                api['expected'](self.raw, c)

    def test_v3_explicit_ordered_parent_creation_without_implicit_nodes(self):
        c = copy.deepcopy(self.contract)
        c.update({'version':3,'create-nodes':[
            {'node':'/display/maps','properties':[]},
            {'node':'/display/maps/map0','properties':[{'property':'trip','value-hex':'00000001'}]}]})
        result = api['apply'](self.raw,c,self.dtc)
        self.assertEqual(api['properties'](result),api['expected'](self.raw,c))
        self.assertEqual(api['reservations'](result),api['reservations'](self.raw))
        for rows in [c['create-nodes'][1:],list(reversed(c['create-nodes'])),c['create-nodes']*2]:
            bad=copy.deepcopy(c);bad['create-nodes']=rows
            with self.assertRaises(ValueError):api['expected'](self.raw,bad)

if __name__ == '__main__':
    unittest.main()
