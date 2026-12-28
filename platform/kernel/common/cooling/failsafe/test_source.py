#!/usr/bin/env python3
"""Preparation I/O guards; native compilation separately checks real source hooks."""
import copy
import hashlib
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parent
API = runpy.run_path(str(BASE/'prepare.py'))
MODEL = runpy.run_path(str(BASE/'check.py'))
BINDINGS = runpy.run_path(str(BASE/'check-bindings.py'))
sha = lambda raw: hashlib.sha256(raw).hexdigest()


class SourceGuards(unittest.TestCase):
    def test_actual_binding_inventory_references_and_partial_probe_floor(self):
        result=BINDINGS['check']()
        self.assertEqual(result['unsafe-controls-rejected'],4)
        self.assertEqual(result['binding-count-cases'],1089)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve();self.before = b'ordinary test input\n'
        self.after = self.before+b'bounded test transformation\n'
        self.lock = {'version':1, 'files':{n:{'before':sha(self.before),'after':sha(self.after)} for n in API['PATHS']},
                     'owned':{n:sha((BASE/s).read_bytes()) for n,s in API['OWNED'].items()}}
        for n in API['PATHS']:
            p=self.root/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(self.before)
        # Isolate filesystem/seal behavior here; no fabricated thermal source is
        # described as native C qualification. That is the separate scbuild job.
        self.real_transform = API['transform']
        self.context = patch.dict(API['prepare'].__globals__, {'transform':lambda texts,thermal_api:{n:self.after.decode() for n in texts}})
        self.context.start();self.addCleanup(self.context.stop)

    def intact(self):
        for n in API['PATHS']: self.assertEqual((self.root/n).read_bytes(),self.before)

    def test_sealed_inputs_and_owned_files_before_selection(self):
        result=API['prepare'](self.root,self.lock)
        for n in API['PATHS']: self.assertEqual((self.root/n).read_bytes(),self.after)
        for n,s in API['OWNED'].items(): self.assertEqual((self.root/n).read_bytes(),(BASE/s).read_bytes())
        self.assertFalse(result['board-curve-or-DT-changed']);self.assertFalse(result['cohort-selected'])
        self.assertEqual(result['default-selection'],'n')
        with self.assertRaises(ValueError): API['prepare'](self.root,self.lock)

    def test_changed_preimage_or_postimage_causes_no_partial_write(self):
        for phase in ['before','after']:
            lock=copy.deepcopy(self.lock);lock['files'][API['PATHS'][-1]][phase]='0'*64
            with self.assertRaises(ValueError): API['prepare'](self.root,lock)
            self.intact()

    def test_include_collision_and_hash_change_precede_source_mutation(self):
        n=next(iter(API['OWNED']));p=self.root/n;p.write_bytes(b'preserve')
        with self.assertRaises(ValueError): API['prepare'](self.root,self.lock)
        self.intact();self.assertEqual(p.read_bytes(),b'preserve');p.unlink()
        lock=copy.deepcopy(self.lock);lock['owned'][n]='0'*64
        with self.assertRaises(ValueError): API['prepare'](self.root,lock)
        self.intact()

    def test_unsupported_path_or_symlink_refused(self):
        lock=copy.deepcopy(self.lock);lock['files']['../escape']={'before':sha(self.before),'after':sha(self.after)}
        with self.assertRaises(ValueError): API['prepare'](self.root,lock)
        n=API['PATHS'][-1];p=self.root/n;p.unlink();p.symlink_to(self.root/'absent')
        with self.assertRaises(ValueError): API['prepare'](self.root,self.lock)
        for other in API['PATHS'][:-1]: self.assertEqual((self.root/other).read_bytes(),self.before)

    def test_actual_native_helper_fault_floor_and_unsafe_controls(self):
        result=MODEL['check']();self.assertEqual(result['cases-per-variant'],1369)
        self.assertEqual(result['unsafe-controls-rejected'],7)
        self.assertFalse(result['profile-or-cohort-selected'])

    def test_unknown_native_api_refused(self):
        with self.assertRaises(ValueError): self.real_transform({n:'' for n in API['PATHS']},'vendor-unknown')


if __name__ == '__main__': unittest.main()
