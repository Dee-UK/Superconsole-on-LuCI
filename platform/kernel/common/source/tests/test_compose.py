#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec=importlib.util.spec_from_file_location('common_compose',Path(__file__).resolve().parents[1]/'compose.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class DeletedSource(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.tree=self.root/'source';self.ref=self.root/'delta';self.tree.mkdir();self.ref.mkdir()
        (self.tree/'obsolete.c').write_bytes(b'old');(self.tree/'keep.c').write_bytes(b'kept');(self.ref/'new.c').write_bytes(b'new')
        g=m.inventory(self.tree);r=m.inventory(self.ref);expected=dict(g);expected.pop('obsolete.c');expected.update(r)
        self.lock={'generic_inventory_sha256':m.identity(g),'composed_inventory_sha256':m.identity(expected),'files':{'obsolete.c':{'generic':g['obsolete.c'],'reference':None},'new.c':{'generic':None,'reference':r['new.c']}}}
        self.plan={'schema':1,'components':[{'id':'pruned','scope':'fixture','qualification':'explicit source delta','files':['obsolete.c']},{'id':'added','scope':'fixture','qualification':'exact input','files':['new.c']}]}
    def test_exact_delete_add_and_untouched_source(self):
        result=m.compose(self.tree,self.ref,self.lock,self.plan);self.assertFalse((self.tree/'obsolete.c').exists());self.assertEqual((self.tree/'keep.c').read_bytes(),b'kept');self.assertEqual(result['source_files'],2)
        self.assertEqual(result['components'][0]['after_inventory_sha256'],result['components'][1]['before_inventory_sha256'])
    def test_late_bad_donor_does_not_delete(self):
        (self.ref/'new.c').write_bytes(b'bad')
        with self.assertRaises(ValueError):m.compose(self.tree,self.ref,self.lock,self.plan)
        self.assertEqual((self.tree/'obsolete.c').read_bytes(),b'old')
    def test_changed_delete_preimage_preserved(self):
        (self.tree/'obsolete.c').write_bytes(b'drift')
        with self.assertRaises(ValueError):m.compose(self.tree,self.ref,self.lock,self.plan)
        self.assertFalse((self.tree/'new.c').exists())
    def test_wrong_result_inventory_never_deletes(self):
        self.lock['composed_inventory_sha256']='0'*64
        with self.assertRaises(ValueError):m.compose(self.tree,self.ref,self.lock,self.plan)
        self.assertTrue((self.tree/'obsolete.c').is_file())
    def test_parent_symlink_rejected(self):
        outside=self.root/'outside';outside.mkdir();(outside/'old.c').write_bytes(b'keep');(self.tree/'escape').symlink_to(outside)
        with self.assertRaises(ValueError):m.safe_file(self.tree,'escape/old.c')
        self.assertEqual((outside/'old.c').read_bytes(),b'keep')
    def test_real_two_family_plans(self):
        import json
        for family in ('mt6890','mt6990'):
            root=Path(__file__).resolve().parents[3]/family
            lock=json.loads((root/'bsp-overlay.lock.json').read_text());plan=json.loads((root/'composition-plan.json').read_text());rows=m.components(lock,plan)
            self.assertEqual(sum(len(x['files']) for x in rows),len(lock['files']))
if __name__=='__main__':unittest.main()
