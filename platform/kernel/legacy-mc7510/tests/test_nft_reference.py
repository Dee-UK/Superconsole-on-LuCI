#!/usr/bin/env python3
"""A complete name reference must retain unknowns and exact-input boundaries."""
import copy
import hashlib
import json
from pathlib import Path
import runpy
import unittest

API=runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/inspect-nft-reference.py'))


class NftReference(unittest.TestCase):
    def test_schema_preserves_reference_only_boundary(self):
        path=Path(__file__).resolve().parents[2]/'common/contracts/legacy-nft-reference-v1.schema.json'
        schema=json.loads(path.read_text());props=schema['properties']
        self.assertFalse(schema['additionalProperties'])
        self.assertEqual(set(schema['required']),set(props))
        for name in ['additional-C-type-layout-qualification-claimed','new-module-admission',
                     'packet-filtering-or-NAT-qualified','full-fw4-qualified',
                     'kernel-handover-qualified','hardware-contacted','deployment-authorised']:
            self.assertIs(props[name]['const'],False)
        self.assertEqual(props['symbol-crc-validations']['const'],0)

    def test_kernel_provider_and_unknown_are_distinct(self):
        native={'builtin':{'status':'native-export-observed','entry-offset':128},
                'external':{'status':'not-observed-in-verified-native-tables'},
                'missing':{'status':'not-observed-in-verified-native-tables'}}
        providers={'external':{'section':'.text','section-offset':4,'GPL-only':True}}
        result=API['resolve']({'missing','external','builtin'},native,providers)
        self.assertEqual(list(result),['builtin','external','missing'])
        self.assertEqual(result['builtin']['owner'],'retained-kernel')
        self.assertEqual(result['external']['owner'],'stock-nfnetlink')
        self.assertEqual(result['missing']['owner'],'not-observed')
        self.assertIn('not a universal unsupported',result['missing']['meaning'])

    def test_wrong_image_and_lock_version_refused_before_module_parsing(self):
        for lock in [{'version':0},{'version':1,'kernel-image-sha256':'0'*64}]:
            with self.subTest(lock=lock),self.assertRaises(ValueError):API['inspect'](b'wrong',b'',b'',lock)

    def test_wrong_core_hash_or_size_refused_before_module_parsing(self):
        sha=lambda raw:hashlib.sha256(raw).hexdigest()
        lock={'version':1,'kernel-image-sha256':sha(b'image'),
              'core':{'sha256':sha(b'core'),'bytes':4}}
        for core,entry in [(b'changed',lock['core']),(b'core',{**lock['core'],'bytes':5})]:
            bad=copy.deepcopy(lock);bad['core']=entry
            with self.assertRaisesRegex(ValueError,'wrong exact module reference: core'):
                API['inspect'](b'image',core,b'',bad)


if __name__=='__main__':unittest.main()
