#!/usr/bin/env python3
"""Source admission rejects unrelated changes even when the final seal is resealed."""
import copy
import hashlib
from pathlib import Path
import runpy
import tempfile
import unittest

API=runpy.run_path(str(Path(__file__).resolve().parents[1]/'wireless/verify-prepared-stage.py'))
sha=lambda raw:hashlib.sha256(raw).hexdigest()


class PreparedStage(unittest.TestCase):
    def fixture(self,root):
        rows={}
        for n in ['drivers/radio.c','Documentation/radio.yaml']:
            p=root/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'before '+n.encode());p.chmod(0o644)
            rows[n]={'before':sha(p.read_bytes()),'after':sha(b'after '+n.encode())}
        (root/'unrelated.txt').write_bytes(b'kept');(root/'unrelated.txt').chmod(0o644)
        inventory=API['SOURCE']['inventory'];identity=API['SOURCE']['identity'];before=identity(inventory(root))
        for n in rows:(root/n).write_bytes(b'after '+n.encode())
        lock={'schema':1,'soc':'mt6990','source-entries':3,'source-inventory-sha256':before,'compiler-inventory-sha256':identity(inventory(root))}
        receipt={'version':1,'soc':'mt6990','property':'mediatek,eeprom-firmware','files':rows,'legacy-source-selection-unchanged':True,'default-eeprom-minimum-size-checked':True,'hardware-qualified':False,'deployment-authorised':False}
        return lock,receipt,{'sources':{'mt6990':rows}}

    def test_exact_stage_is_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();lock,r,w=self.fixture(root);before=API['SOURCE']['inventory'](root)
            proof=API['verify'](root,r,lock,w);self.assertFalse(proof['undeclared-source-changes']);self.assertEqual(API['SOURCE']['inventory'](root),before)
            r['hardware-qualified']=True
            with self.assertRaises(ValueError):API['verify'](root,r,lock,w)

    def test_resealed_unrelated_changes_refused(self):
        for mutation in ['extra','mode','contents']:
            with self.subTest(mutation=mutation),tempfile.TemporaryDirectory() as d:
                root=Path(d).resolve();lock,r,w=self.fixture(root)
                if mutation=='extra':(root/'unknown.txt').write_bytes(b'extra');lock['source-entries']+=1
                elif mutation=='mode':(root/'unrelated.txt').chmod(0o755)
                else:(root/'unrelated.txt').write_bytes(b'changed')
                lock['compiler-inventory-sha256']=API['SOURCE']['identity'](API['SOURCE']['inventory'](root))
                with self.assertRaisesRegex(ValueError,'outside'):API['verify'](root,r,lock,w)

    def test_resealed_symlink_and_missing_stage_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();lock,r,w=self.fixture(root);p=root/'drivers/radio.c';p.unlink();p.symlink_to(root/'unrelated.txt')
            lock['compiler-inventory-sha256']=API['SOURCE']['identity'](API['SOURCE']['inventory'](root))
            with self.assertRaisesRegex(ValueError,'postimage'):API['verify'](root,r,lock,w)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();lock,r,w=self.fixture(root);(root/'drivers/radio.c').write_bytes(b'before drivers/radio.c')
            with self.assertRaises(ValueError):API['verify'](root,r,lock,w)


if __name__=='__main__':unittest.main()
