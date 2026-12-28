#!/usr/bin/env python3
import copy
import importlib.util
from pathlib import Path
import tempfile
import unittest
spec=importlib.util.spec_from_file_location('compose',Path(__file__).resolve().parents[1]/'recipe/compose-bsp.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class Composition(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.tree=Path(self.tmp.name)/'generic';self.ref=Path(self.tmp.name)/'reference'
        self.tree.mkdir();self.ref.mkdir()
        for root,contents in ((self.tree,{'old.c':b'generic','keep.c':b'kept'}),(self.ref,{'old.c':b'BSP','new.c':b'added'})):
            for n,b in contents.items(): (root/n).write_bytes(b)
        g=m.inventory(self.tree);r=m.inventory(self.ref);e=dict(g);e.update(r)
        self.lock={'generic_inventory_sha256':m.identity(g),'composed_inventory_sha256':m.identity(e),
                   'files':{n:{'generic':g.get(n),'reference':v} for n,v in r.items()}}
    def test_complete_composition(self):
        result=m.compose(self.tree,self.ref,self.lock)
        self.assertEqual(result['source_files'],3)
        self.assertEqual((self.tree/'keep.c').read_bytes(),b'kept')
        self.assertEqual((self.tree/'new.c').read_bytes(),b'added')
    def plan(self):
        return {'schema':1,'components':[
            {'id':'existing','scope':'candidate-common','qualification':'fixture only','files':['old.c']},
            {'id':'feature','scope':'optional-feature','qualification':'fixture only','files':['new.c']}]}
    def test_staged_matches_original_inventory(self):
        result=m.compose(self.tree,self.ref,self.lock,self.plan())
        self.assertEqual([r['component'] for r in result['components']],['existing','feature'])
        self.assertEqual(result['components'][0]['after_inventory_sha256'],result['components'][1]['before_inventory_sha256'])
        self.assertEqual(result['components'][-1]['after_inventory_sha256'],self.lock['composed_inventory_sha256'])
    def test_invalid_plan_never_writes(self):
        for kind in ('missing','duplicate','unknown','duplicate-id','empty'):
            plan=self.plan()
            if kind=='missing':plan['components'].pop()
            if kind=='duplicate':plan['components'][1]['files'].append('old.c')
            if kind=='unknown':plan['components'][1]['files'].append('unknown.c')
            if kind=='duplicate-id':plan['components'][1]['id']='existing'
            if kind=='empty':plan['components'][1]['files']=[]
            with self.assertRaises(ValueError):m.compose(self.tree,self.ref,self.lock,plan)
            self.assertEqual((self.tree/'old.c').read_bytes(),b'generic')
            self.assertFalse((self.tree/'new.c').exists())
    def test_real_plan_exact_coverage(self):
        import json
        base=Path(__file__).resolve().parents[1]
        lock=json.loads((base/'bsp-overlay.lock.json').read_text())
        plan=json.loads((base/'composition-plan.json').read_text())
        rows=m.components(lock,plan)
        self.assertEqual(sum(len(r['files']) for r in rows),1208)
    def test_changed_unrelated_generic_rejected(self):
        (self.tree/'keep.c').write_bytes(b'drift')
        with self.assertRaises(ValueError):m.compose(self.tree,self.ref,self.lock)
        self.assertEqual((self.tree/'old.c').read_bytes(),b'generic')
    def test_unknown_generic_file(self):
        (self.tree/'extra').touch()
        with self.assertRaises(ValueError):m.compose(self.tree,self.ref,self.lock)
    def test_late_donor_mismatch_no_partial_write(self):
        (self.ref/'new.c').write_bytes(b'wrong')
        with self.assertRaises(ValueError):m.compose(self.tree,self.ref,self.lock)
        self.assertEqual((self.tree/'old.c').read_bytes(),b'generic')
        self.assertFalse((self.tree/'new.c').exists())
    def test_donor_symlink(self):
        (self.ref/'new.c').unlink();(self.ref/'new.c').symlink_to(self.ref/'old.c')
        with self.assertRaises(ValueError):m.compose(self.tree,self.ref,self.lock)
    def test_donor_mode_changed(self):
        (self.ref/'new.c').chmod(0o700)
        with self.assertRaises(ValueError):m.compose(self.tree,self.ref,self.lock)
    def test_output_inventory_tampered(self):
        self.lock['composed_inventory_sha256']='0'*64
        with self.assertRaises(ValueError):m.compose(self.tree,self.ref,self.lock)
        self.assertEqual((self.tree/'old.c').read_bytes(),b'generic')
    def test_escape(self):
        with self.assertRaises(ValueError):m.safe_file(self.tree,'../outside')
    def test_repeat_rejected(self):
        m.compose(self.tree,self.ref,self.lock)
        with self.assertRaises(ValueError):m.compose(self.tree,self.ref,self.lock)
    def test_symlink_inventory_preserved(self):
        (self.tree/'alias').symlink_to('keep.c')
        self.assertEqual(m.inventory(self.tree)['alias'],{'type':'symlink','target':'keep.c'})

if __name__=='__main__':unittest.main()
