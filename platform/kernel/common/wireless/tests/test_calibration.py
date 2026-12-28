#!/usr/bin/env python3
import copy
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import struct
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
module = runpy.run_path(str(BASE/'calibration.py'))
dt = runpy.run_path(str(BASE/'prepare-calibration-dt.py'))
CONTRACT = json.loads((BASE.parent/'features/profiles/e5-250ma.json').read_text())['board-contracts']['wireless-calibration']


class Calibration(unittest.TestCase):
    def setUp(self):
        self.contract = copy.deepcopy(CONTRACT)
        self.before = {'/': {'compatible': b'example,fixture\0'},
                       '/ethernet@11021000': {'mac-address': b'\x02\x10\x20\x30\x40\x50', 'status': b'disable\0'}}
        for row in self.contract['radios']:
            self.before[row['node']] = {'mediatek,eeprom-data': b'\x7a'*3584,
                                        'compatible': b'mediatek,mt76\0'}

    def test_declared_semantic_delta_preserves_other_properties(self):
        after = dt['expected'](self.before, self.contract)
        self.assertEqual(after['/'], self.before['/'])
        self.assertEqual(after['/ethernet@11021000'], {'status': b'disable\0'})
        for row in self.contract['radios']:
            self.assertNotIn('mediatek,eeprom-data', after[row['node']])
            self.assertEqual(after[row['node']]['mediatek,eeprom-firmware'], row['firmware'].encode()+b'\0')

    def test_consumer_checks_actual_dt_selection_and_identity(self):
        after = dt['expected'](self.before, self.contract)
        module['verify_nodes'](after, self.contract)
        path = self.contract['radios'][0]['node']
        for name, value in [('mediatek,eeprom-firmware', b'wrong.bin\0'),
                            ('mediatek,eeprom-data', b'private'),
                            ('mediatek,mtd-eeprom', b''),
                            ('nvmem-cell-names', b'eeprom\0')]:
            changed = copy.deepcopy(after); changed[path][name] = value
            with self.assertRaises(ValueError): module['verify_nodes'](changed, self.contract)
        after['/other'] = {'mac-address': b'\x02\x10\x20\x30\x40\x50'}
        with self.assertRaises(ValueError): module['verify_nodes'](after, self.contract)

    def test_rejects_ambiguous_missing_or_incomplete_calibration(self):
        path = self.contract['radios'][0]['node']
        for key, value in [('mediatek,eeprom-firmware', b'other\0'),
                           ('mediatek,mtd-eeprom', b''), ('nvmem-cell-names', b'eeprom\0'),
                           ('mediatek,eeprom-data', b'short')]:
            before = copy.deepcopy(self.before); before[path][key] = value
            with self.assertRaises(ValueError): dt['expected'](before, self.contract)
        del self.before[path]
        with self.assertRaises(ValueError): dt['expected'](self.before, self.contract)

    def test_rejects_undeclared_identity_in_another_node(self):
        for key in ('serial-number', 'local-mac-address', 'mediatek,eeprom-data'):
            before = copy.deepcopy(self.before); before['/other'] = {key: b'private'}
            with self.assertRaises(ValueError): dt['expected'](before, self.contract)

    def test_validates_source_version_paths_sizes_and_exclusivity(self):
        module['validate'](self.contract)
        mutations = [('version', True), ('version', 2), ('source', 'raw-nand'),
                     ('software-integration-complete', 'yes'), ('radios', []),
                     ('remove-mac-addresses-from', ['/a', '/a'])]
        for key, value in mutations:
            changed = copy.deepcopy(self.contract); changed[key] = value
            with self.assertRaises(ValueError): module['validate'](changed)
        for key, value in [('node', '/a/../b'), ('firmware', '/absolute.bin'),
                           ('factory-file', 'a;command'), ('offset', True),
                           ('offset', 0xffffffff), ('length', 3583)]:
            changed = copy.deepcopy(self.contract); changed['radios'][0][key] = value
            with self.assertRaises(ValueError): module['validate'](changed)
        for key in ('node', 'firmware'):
            changed = copy.deepcopy(self.contract); changed['radios'][1][key] = changed['radios'][0][key]
            with self.assertRaises(ValueError): module['validate'](changed)
        self.contract['factory-partition']['read-only'] = False
        with self.assertRaises(ValueError): module['validate'](self.contract)

    def test_config_evidence_cannot_claim_a_missing_helper(self):
        self.contract.update({'required-config': module['CONFIG'], 'observed-config': module['CONFIG'],
                              'configuration-requirements-met': True})
        module['validate'](self.contract, resolved=True)
        self.contract['observed-config'] = dict(module['CONFIG'], CONFIG_FW_LOADER_USER_HELPER='n')
        with self.assertRaises(ValueError): module['validate'](self.contract, resolved=True)
        self.contract['configuration-requirements-met'] = False
        module['validate'](self.contract, resolved=True)

    @unittest.skipUnless(shutil.which('dtc'), 'native dtc not installed')
    def test_actual_dtc_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, out = (Path(tmp)/v for v in ('fixture.dts', 'fixture.dtb'))
            # Synthetic EEPROM bytes and addresses only, never a hardware fixture.
            radio = lambda name: name+' { wifi@0,0 { compatible="mediatek,mt76"; mediatek,eeprom-data=['+'7a '*3584+']; }; };'
            src.write_text('/dts-v1/; / { compatible="example,fixture"; ethernet@11021000 { status="disable"; mac-address=[02 10 20 30 40 50]; }; '
                           'pcie@11288000 {'+radio('pcie@0,0')+'}; pcie@11280000 {'+radio('pcie@0,0')+'}; };')
            subprocess.run(['dtc', '-q', '-I', 'dts', '-O', 'dtb', '-o', str(out), str(src)], check=True)
            raw = out.read_bytes(); before = dt['properties'](raw)
            self.assertEqual(dt['properties'](dt['prepare'](raw, self.contract, Path(shutil.which('dtc')))),
                             dt['expected'](before, self.contract))

    @unittest.skipUnless(shutil.which('dtc'), 'native dtc not installed')
    def test_final_composed_board_reuses_contract_without_rewriting_payload(self):
        table=runpy.run_path(str(BASE.parent/'tools/dt-table.py'))
        with tempfile.TemporaryDirectory() as tmp:
            source,out=(Path(tmp)/name for name in ['fixture.dts','fixture.dtb'])
            source.write_text('/dts-v1/; / { pcie@11288000 { pcie@0,0 { wifi@0,0 {'
                              'mediatek,eeprom-firmware="mediatek/calibration/wifi-2g.bin"; }; }; };'
                              'pcie@11280000 { pcie@0,0 { wifi@0,0 {'
                              'mediatek,eeprom-firmware="mediatek/calibration/wifi-5g.bin"; }; }; };'
                              'nfi { boot-control { compatible="mediatek,lk-ab0-nandx"; }; }; };')
            subprocess.run(['dtc','-q','-I','dts','-O','dtb','-o',str(out),str(source)],check=True)
            raw=out.read_bytes();image=table['wrap'](raw)
            receipt=dt['verify_final'](raw,image,self.contract,'board.dtb','board.dtimg')
            self.assertTrue(receipt['verification-only']);self.assertEqual(out.read_bytes(),raw)
            self.assertEqual(receipt['artifacts'],{'board.dtb':hashlib.sha256(raw).hexdigest(),'board.dtimg':hashlib.sha256(image).hexdigest()})
            self.assertFalse(receipt['hardware-qualified'])
            for changed in [image[:-1],image[:-1]+bytes([image[-1]^1])]:
                with self.assertRaises(ValueError):dt['verify_final'](raw,changed,self.contract,'board.dtb','board.dtimg')
            wrong=copy.deepcopy(self.contract);wrong['radios'][0]['firmware']='wrong.bin'
            with self.assertRaises(ValueError):dt['verify_final'](raw,image,wrong,'board.dtb','board.dtimg')

    @unittest.skipUnless(shutil.which('dtc'), 'native dtc not installed')
    def test_cohort_receipt_and_container_cannot_substitute_another_source(self):
        verify = runpy.run_path(str(BASE.parent/'tools/verify-artifacts.py'))['check_wireless_calibration']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); source, out = root/'fixture.dts', root/'fixture.dtb'
            source.write_text('/dts-v1/; / { pcie@11288000 { pcie@0,0 { wifi@0,0 {'
                              'mediatek,eeprom-firmware="mediatek/calibration/wifi-2g.bin"; }; }; };'
                              'pcie@11280000 { pcie@0,0 { wifi@0,0 {'
                              'mediatek,eeprom-firmware="mediatek/calibration/wifi-5g.bin"; }; }; }; };')
            subprocess.run(['dtc', '-q', '-I', 'dts', '-O', 'dtb', '-o', str(out), str(source)], check=True)
            raw = out.read_bytes(); image = bytearray(40)+raw
            struct.pack_into('>I', image, 0, 0xd7b7ab1e)
            struct.pack_into('>II', image, 32, len(raw), 40)
            (root/'fixture.dtimg').write_bytes(image)
            artifacts = {name: hashlib.sha256((root/name).read_bytes()).hexdigest()
                         for name in ('fixture.dtb', 'fixture.dtimg')}
            src = {'version': 1, 'soc': 'mt6890', 'property': self.contract['property'],
                   'files': json.loads((BASE/'source.lock.json').read_text())['sources']['mt6890']}
            receipt = {'version': 1, 'embedded-unit-addresses-and-radio-eeprom': False,
                       'contract-sha256': hashlib.sha256(json.dumps(self.contract, sort_keys=True).encode()).hexdigest(),
                       'artifacts': artifacts}
            (root/'wireless-calibration-source.json').write_text(json.dumps(src))
            receipt_path = root/'wireless-calibration-dt.json'; receipt_path.write_text(json.dumps(receipt))
            m = {'profile': {'soc': 'mt6890'}, 'device-tree': {'artifacts': list(artifacts)}, 'artifacts': artifacts}
            verify(m, root, self.contract)
            for key, value in [('version', True), ('contract-sha256', '0'*64),
                               ('embedded-unit-addresses-and-radio-eeprom', True)]:
                wrong = dict(receipt); wrong[key] = value; receipt_path.write_text(json.dumps(wrong))
                with self.assertRaises(ValueError): verify(m, root, self.contract)
            receipt_path.write_text(json.dumps(receipt))
            wrong = dict(src, soc='mt6990')
            (root/'wireless-calibration-source.json').write_text(json.dumps(wrong))
            with self.assertRaises(ValueError): verify(m, root, self.contract)
            wrong = dict(src, soc='unknown', files=None)
            (root/'wireless-calibration-source.json').write_text(json.dumps(wrong))
            m['profile']['soc'] = 'unknown'
            with self.assertRaises(ValueError): verify(m, root, self.contract)
            m['profile']['soc'] = 'mt6890'
            (root/'wireless-calibration-source.json').write_text(json.dumps(src))
            # Coherent receipt hashes do not excuse a container carrying another DT.
            image[-1] ^= 1; (root/'fixture.dtimg').write_bytes(image)
            artifacts['fixture.dtimg'] = hashlib.sha256(image).hexdigest()
            receipt_path.write_text(json.dumps(receipt))
            with self.assertRaises(ValueError): verify(m, root, self.contract)


if __name__ == '__main__':
    unittest.main()
