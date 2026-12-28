#!/usr/bin/env python3
"""Legitimate sealed feature unions retain exact source and conflict safeguards."""
import copy
from pathlib import Path
import runpy
import tempfile
import unittest

BASE=Path(__file__).resolve().parent
API=runpy.run_path(str(BASE/'install-on-sealed-source.py'))
FIX=runpy.run_path(str(BASE/'test_integration.py'))['Integration']()
SOURCE=API['SOURCE']

class Composition(unittest.TestCase):
    def fixture(self,root):
        tree,driver,reference=FIX.fixture(root)
        (tree/'other-native-feature.c').write_bytes(b'owned native feature\n')
        rows=SOURCE['inventory'](tree)
        seal={'source-inventory-sha256':SOURCE['identity'](rows),'source-entries':len(rows)}
        return tree,driver,reference,seal
    def test_nonoverlapping_features_compose_without_mutating_original_locks(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree,driver,ref,seal=self.fixture(Path(tmp));old=copy.deepcopy(ref)
            proof=API['install'](tree,driver,seal,ref)
            self.assertEqual(ref,old);self.assertFalse(proof['source-parent-conflicts'])
            self.assertEqual((tree/'other-native-feature.c').read_bytes(),b'owned native feature\n')
            self.assertEqual(proof['installation']['linux-output-inventory-sha256'],SOURCE['identity'](SOURCE['inventory'](tree)))
    def test_drift_parent_collision_and_product_changes_refused_before_writes(self):
        for change in ['drift','parent-conflict','driver','destination-conflict','postimage']:
            with self.subTest(change=change),tempfile.TemporaryDirectory() as tmp:
                tree,driver,ref,seal=self.fixture(Path(tmp))
                if change=='drift':(tree/'unexpected.c').write_bytes(b'unknown')
                if change=='parent-conflict':
                    (tree/'parent').write_bytes(b'conflicting other feature\n')
                if change=='destination-conflict':
                    p=tree/API['INSTALL']['PREFIX']/'driver.c';p.parent.mkdir(parents=True);p.write_bytes(b'conflict')
                if change in ['parent-conflict','destination-conflict']:
                    rows=SOURCE['inventory'](tree);seal.update({'source-inventory-sha256':SOURCE['identity'](rows),'source-entries':len(rows)})
                if change=='driver':(driver/'driver.c').write_bytes(b'changed')
                if change=='postimage':ref['parents']['parent']['after']='0'*64
                before=SOURCE['inventory'](tree)
                with self.assertRaises(ValueError):API['install'](tree,driver,seal,ref)
                self.assertEqual(SOURCE['inventory'](tree),before)

if __name__=='__main__':unittest.main()
