#!/usr/bin/env python3
"""Declared compiled fragments participate in firmware source closure."""
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest

API=runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/qualify-firmware-inventory.py'))


class FirmwareInventory(unittest.TestCase):
    def fixture(self,root,suffixes=None,fragment=b'int harmless;\n'):
        source=root/'driver';source.mkdir()
        (source/'driver.c').write_bytes(b'int builtin;\n');(source/'helper.inc').write_bytes(fragment)
        selected=suffixes if suffixes is not None else ['.c','.h','.S']
        files={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
               for p in sorted(source.iterdir()) if p.suffix in selected}
        row={'source-scopes':['driver'],'source-count':len(files),
             'inventory-sha256':hashlib.sha256(json.dumps(files,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
             'firmware-loader-references':[]}
        if suffixes is not None:row['source-suffixes']=suffixes
        return {'features':{'fixture':row}}

    def test_legacy_lock_scope_unchanged_and_new_fragment_explicit(self):
        for formats in [None,['.c','.h','.S','.inc']]:
            with self.subTest(formats=formats),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);lock=self.fixture(root,formats);result=API['qualify_scopes'](root,lock)
                self.assertTrue(result['fixture']['complete']);self.assertEqual(result['fixture']['firmware'],[])
                self.assertEqual(result['fixture']['source-count'],1 if formats is None else 2)

    def test_resealed_fragment_firmware_call_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);lock=self.fixture(root,['.c','.h','.S','.inc'],b'request_firmware_direct(&fw, name, dev);\n')
            with self.assertRaises(ValueError):API['qualify_scopes'](root,lock)

    def test_c_source_cannot_be_hidden_by_format_selection(self):
        for formats in [[],['.inc'],['.c','.h','.S','.c'],['.c','.h','.S','../inc']]:
            with self.subTest(formats=formats),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);lock=self.fixture(root,formats)
                with self.assertRaises(ValueError):API['qualify_scopes'](root,lock)

    def test_explicit_compiled_files_use_the_same_inventory_and_loader_checks(self):
        for raw in [b'int harmless;\n',b'firmware_request_nowarn(&fw, name, dev);\n']:
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);lock=self.fixture(root,['.c','.h','.S','.inc'],raw)
                row=lock['features']['fixture'];row['source-scopes']=['driver/driver.c','driver/helper.inc']
                if b'firmware_request' in raw:
                    with self.assertRaises(ValueError):API['qualify_scopes'](root,lock)
                else:
                    self.assertEqual(API['qualify_scopes'](root,lock)['fixture']['source-count'],2)
                    (root/'driver/helper.inc').unlink();(root/'driver/helper.inc').symlink_to(root/'driver/driver.c')
                    with self.assertRaises(ValueError):API['qualify_scopes'](root,lock)

    def test_release_review_must_cover_the_same_wireless_files(self):
        base=Path(__file__).resolve().parents[2]
        lock=json.loads((base/'mt6890/e5-618-firmware-inventory.lock.json').read_text());lock['features']={}
        profile=json.loads((base/'common/features/profiles/e5-618-1.json').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in lock['wireless-source']:
                (root/name).parent.mkdir(parents=True,exist_ok=True);(root/name).write_bytes(name.encode())
            with self.assertRaisesRegex(ValueError,'request source differs'):API['qualify'](root,profile,lock,root)
            lock['wireless-source']={n:hashlib.sha256(n.encode()).hexdigest() for n in lock['wireless-source']}
            with self.assertRaises(FileNotFoundError):API['qualify'](root,profile,lock,root) # sources accepted; no kernel.config here
            lock['wireless-source'].popitem()
            with self.assertRaisesRegex(ValueError,'different files'):API['qualify'](root,profile,lock,root)

    def test_scope_cannot_leave_prepared_tree_or_follow_an_aliased_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);lock=self.fixture(root)
            for scope in ['../driver',str(root/'driver'),None,'']:
                lock['features']['fixture']['source-scopes']=[scope]
                with self.assertRaisesRegex(ValueError,'relative firmware source scope'):API['qualify_scopes'](root,lock)
            (root/'alias').symlink_to(root/'driver',target_is_directory=True)
            lock['features']['fixture']['source-scopes']=['alias/driver.c']
            with self.assertRaisesRegex(ValueError,'scope symlink'):API['qualify_scopes'](root,lock)


if __name__=='__main__':unittest.main()
