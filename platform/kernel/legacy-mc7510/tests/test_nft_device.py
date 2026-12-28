#!/usr/bin/env python3
"""Fail-closed source staging and ARM64 accessor-witness boundaries."""
import hashlib
from pathlib import Path
import runpy
import struct
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]/'nft'
API = runpy.run_path(str(BASE/'prepare-device.py'))
COMPILER = runpy.run_path(str(BASE/'compile-device.py'))
sha = lambda b: hashlib.sha256(b).hexdigest()


class DeviceViews(unittest.TestCase):
    def fixture(self, root):
        texts = {n: '#include <linux/netfilter.h>\n'+''.join(v+';\n' for v in reads)
                 for n, reads in API['TYPE'].items()}
        texts.update({n: 'dev_net(dev);\n'*count for n, count in API['OWNER'].items()})
        after = API['transform'](texts)
        lock = {'version': 1, 'files': {n: {'before': sha(s.encode()), 'after': sha(after[n].encode())}
                                      for n, s in texts.items()},
                'headers': {n: sha((BASE/n).read_bytes()) for n in API['HEADERS']},
                'namespace-source-lock-sha256': sha((BASE/'namespace-source.lock.json').read_bytes())}
        for name, text in texts.items():
            p = root/name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)
        return texts, lock

    def test_real_boundary_and_reapplication(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve(); texts, lock = self.fixture(root)
            result = API['prepare'](root, lock)
            self.assertEqual(result['device-owner-reads-migrated'], 9)
            self.assertEqual(result['device-type-reads-migrated'], 4)
            self.assertFalse(result['new-module-admission'])
            for name in texts:
                self.assertEqual(sha((root/name).read_bytes()), lock['files'][name]['after'])
            with self.assertRaises(ValueError): API['prepare'](root, lock)

    def test_all_inputs_checked_before_mutation(self):
        for change in ['source', 'postimage', 'header', 'existing-header', 'symlink', 'namespace', 'stage']:
            with self.subTest(change=change), tempfile.TemporaryDirectory() as d:
                root = Path(d).resolve(); texts, lock = self.fixture(root)
                last = sorted(texts)[-1]
                if change == 'source': (root/last).write_text(texts[last]+'/* drift */')
                if change == 'postimage': lock['files'][last]['after'] = '0'*64
                if change == 'header': lock['headers']['owner_view54.h'] = '0'*64
                if change == 'existing-header': (root/'net/netfilter/owner_view54.h').write_text('unique state')
                if change == 'symlink':
                    p = root/last; p.unlink(); p.symlink_to('missing-source')
                if change == 'namespace': lock['namespace-source-lock-sha256'] = '0'*64
                if change == 'stage':
                    p = root/'net/other.c'; p.write_text('unique prior-stage state')
                    lock['input-stage'] = {'net/other.c': '0'*64}
                    lock['input-set-source-lock-sha256'] = sha((BASE/'sets-source.lock.json').read_bytes())
                before = {str(p.relative_to(root)): (p.read_bytes() if p.is_file() else None)
                          for p in root.rglob('*') if not p.is_dir()}
                with self.assertRaises(ValueError): API['prepare'](root, lock)
                after = {str(p.relative_to(root)): (p.read_bytes() if p.is_file() else None)
                         for p in root.rglob('*') if not p.is_dir()}
                self.assertEqual(before, after)

    def test_profile_load_witness_is_not_a_coincidental_read(self):
        f = COMPILER['load_offset']
        def word(op, scale, offset, base=0, dest=0):
            return struct.pack('<I', op | (offset//scale)<<10 | base<<5 | dest)
        self.assertTrue(f(word(0x79400000, 2, 564), 0x79400000, 2, 564))
        self.assertTrue(f(word(0xf9400000, 8, 1248), 0xf9400000, 8, 1248))
        for b in [word(0x79400000, 2, 566), word(0x79400000, 2, 564, base=1),
                  word(0x79400000, 2, 564, dest=1), word(0xb9400000, 4, 564)]:
            self.assertFalse(f(b, 0x79400000, 2, 564))
        with self.assertRaises(ValueError): f(b'bad', 0xf9400000, 8, 1248)

    def test_complete_anchor_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            texts, _ = self.fixture(Path(d))
            for name in texts:
                for suffix in ['', texts[name]*2]:
                    changed = dict(texts); changed[name] = suffix
                    with self.assertRaises(ValueError): API['transform'](changed)
            changed = dict(texts); changed.pop(next(iter(changed)))
            with self.assertRaises(ValueError): API['transform'](changed)

    def test_component_imports_require_real_aggregate_membership(self):
        prefix = 'cmd_net/netfilter/nf_tables.o := ld -r -o net/netfilter/nf_tables.o '
        required = ['net/netfilter/nft_meta.o', 'net/netfilter/nf_tables_api.o']
        self.assertEqual(COMPILER['core_members'](prefix+' '.join(required), required), required)
        for command in [prefix+required[0], prefix+' '.join(required+[required[0]]),
                        prefix.replace('nf_tables.o :=', 'other.o :='), prefix.replace('-r ', '')]:
            with self.assertRaises(ValueError): COMPILER['core_members'](command, required)


if __name__ == '__main__': unittest.main()
