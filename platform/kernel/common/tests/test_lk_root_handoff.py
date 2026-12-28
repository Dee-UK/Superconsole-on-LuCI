#!/usr/bin/env python3
"""Root-seed loss, stale slot pins and early storage gaps must fail before assembly."""
import copy
import hashlib
import json
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[4]
API = runpy.run_path(str(ROOT / 'platform/kernel/common/tools/check-lk-root-handoff.py'))
CONTRACT = ROOT / 'platform/kernel/mt6890/dts/y5-lk-root.contract.json'


class RootHandoff(unittest.TestCase):
    def setUp(self):
        self.contract = json.loads(CONTRACT.read_text())
        self.args = ('console=ttyS0,921600n1 root=' + self.contract['root-seed'] +
                     ' rootwait ro rootfstype=squashfs')
        self.tree = {'/chosen': {'bootargs': self.args.encode() + b'\0'}}
        self.config = {s: 'y' for s in self.contract['kernel-config']}
        self.inventory = [copy.deepcopy(p) for s in self.contract['slots'].values() for p in s['partitions'].values()]

    def check(self):
        return API['inspect'](self.tree, self.config, self.inventory, self.contract)

    def test_source_input_can_pass_without_firmware_or_live_binary_claim(self):
        result = self.check()
        self.assertTrue(result['root-seed-present'])
        self.assertEqual(result['native-partition-mappings-checked'], 6)
        self.assertFalse(result['firmware-admitted'])
        self.assertFalse(result['matching-live-lk-binary-proven'])

    def test_missing_seed_and_slot_pinned_root_refused(self):
        candidates = ['', self.args.replace('root=' + self.contract['root-seed'], ''),
            self.args.replace(self.contract['root-seed'], self.contract['slots']['b']['root-device']),
            self.args + ' root=/dev/ram', self.args + ' root=' + self.contract['root-seed'],
            self.args.replace('rootwait', ''), self.args + ' rw', self.args + ' rootfstype=ext4']
        for args in candidates:
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.tree['/chosen']['bootargs'] = args.encode() + b'\0'
                self.check()
        self.tree = {'/chosen': {}}
        with self.assertRaises(ValueError): self.check()

    def test_stale_trial_secondary_and_ambiguous_command_lines_refused(self):
        for arg in ['y5_trial_return=600', 'init=/etc/preinit', 'bootslot=b', 'slub_debug=FZPU']:
            self.tree['/chosen']['bootargs'] = (self.args + ' ' + arg).encode() + b'\0'
            with self.subTest(arg=arg), self.assertRaises(ValueError): self.check()
        self.tree['/chosen']['bootargs'] = self.args.encode() + b'\0'
        for key in ['bootargs-append', 'bootargs_ext']:
            self.tree['/chosen'][key] = b'root=/dev/ram\0'
            with self.assertRaises(ValueError): self.check()
            del self.tree['/chosen'][key]
        for raw in [self.args.encode(), self.args.encode()+b'\0hidden\0', b'root="/dev/test"\0']:
            self.tree['/chosen']['bootargs'] = raw
            with self.assertRaises(ValueError): self.check()

    def test_early_dependency_must_be_builtin_and_partition_mapping_exact(self):
        for symbol in self.config:
            self.config[symbol] = 'm'
            with self.subTest(symbol=symbol), self.assertRaises(ValueError): self.check()
            self.config[symbol] = 'y'
        for key, value in [('bytes', 512), ('device', '/dev/wrong'), ('label', 'wrong')]:
            old = self.inventory[0][key]; self.inventory[0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError): self.check()
            self.inventory[0][key] = old
        self.inventory.append(copy.deepcopy(self.inventory[0]))
        with self.assertRaises(ValueError): self.check()

    def test_native_header_pin_and_semantic_values_checked(self):
        c = self.contract
        raw = ('#define SEED "root=' + c['root-seed'] + '"\n' +
               ''.join('#define ROOT_' + s.upper() + ' "root=' + v['root-device'] + '"\n' for s,v in c['slots'].items())).encode()
        c['native-header'] = {'sha256': hashlib.sha256(raw).hexdigest(), 'seed-symbol':'SEED',
            'slot-symbols': {'a':'ROOT_A', 'b':'ROOT_B'}}
        API['header_check'](raw,c)
        with self.assertRaises(ValueError): API['header_check'](raw+b'\n',c)
        c['slots']['a']['root-device'] = c['slots']['b']['root-device']
        with self.assertRaises(ValueError): API['header_check'](raw,c)

    def test_software_receipt_cannot_promote_live_lk_or_firmware(self):
        for key in self.contract['qualification']:
            self.contract['qualification'][key] = True
            with self.subTest(key=key), self.assertRaises(ValueError): self.check()
            self.contract['qualification'][key] = False


if __name__ == '__main__': unittest.main()
