#!/usr/bin/env python3
"""Reused module inputs come from the release inventory, without invented CRCs."""
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

API = runpy.run_path(str(Path(__file__).resolve().parents[1]/'nft/link-reference-modules.py'))


class ModuleAssembly(unittest.TestCase):
    def test_only_manifest_artifacts_with_unchanged_bytes_can_be_consumed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); (root/'artifacts').mkdir()
            path = root/'artifacts/payload.o'; path.write_bytes(b'original')
            manifest = {'artifacts': {'payload.o': hashlib.sha256(b'original').hexdigest()}}
            self.assertEqual(API['release_artifact'](root, manifest, 'payload.o'), path)
            for name in ['../payload.o', '/payload.o', 'unlisted.o']:
                with self.assertRaises(ValueError): API['release_artifact'](root, manifest, name)
            path.write_bytes(b'changed')
            with self.assertRaises(ValueError): API['release_artifact'](root, manifest, 'payload.o')
            path.unlink(); path.symlink_to(root/'missing')
            with self.assertRaises(ValueError): API['release_artifact'](root, manifest, 'payload.o')

    def test_modpost_gets_native_licensing_namespaces_and_provider_ownership(self):
        plain = {'GPL-only': False, 'namespace': ''}
        gpl = {'GPL-only': True, 'namespace': 'NET'}
        text = API['symbol_rows']({'ordinary': plain, 'restricted': gpl}, {'provider': {'module_api': gpl}})
        self.assertIn('restricted\tvmlinux\tEXPORT_SYMBOL_GPL\tNET\n', text)
        self.assertIn('module_api\tprovider\tEXPORT_SYMBOL_GPL\tNET\n', text)
        self.assertTrue(all(line.startswith('0x00000000\t') for line in text.splitlines()))

    def test_ambiguous_native_or_module_export_owner_is_refused(self):
        item = {'GPL-only': False, 'namespace': ''}
        for native, modules in [({'api': item}, {'module': {'api': item}}),
                                ({}, {'first': {'api': item}, 'second': {'api': item}})]:
            with self.assertRaises(ValueError): API['symbol_rows'](native, modules)

    def test_candidate_providers_require_same_source_configuration_identity_and_owner(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); (root/'artifacts').mkdir()
            module = b'module-input'; digest = hashlib.sha256(module).hexdigest()
            report = {'new-module-admission':False,'configuration-sha256':'config',
                      'source-reference-manifest-sha256':'source','modules':{'nf_tables':{'sha256':digest}}}

            def run(changed=None, rows=''):
                current = {**report,**(changed or {})}
                raw = (json.dumps(current)+'\n').encode()
                (root/'artifacts/lifetime.json').write_bytes(raw)
                (root/'artifacts/nf_tables.ko').write_bytes(module)
                (root/'manifest.json').write_text(json.dumps({'build_id':'provider-build','artifacts':{
                    'lifetime.json':hashlib.sha256(raw).hexdigest(),'nf_tables.ko':digest}}))
                with patch.dict(API['CORE']['ELF'],{
                    'unversioned_module':lambda _: (set(),set(),{'name':['nf_tables'],'vermagic':['same'],'depends':['nfnetlink']}),
                    'sections':lambda _: {'.gnu.linkonce.this_module':bytes(640),'__ksymtab':b'exports'}}), \
                     patch.dict(API['CORE']['EXPORTS'],{'exports':lambda _: {'core_api':{'GPL-only':True,'namespace':''}}}):
                    return API['candidate_providers'](rows,root,['nf_tables'],'lifetime.json','source','config',['same'],640)

            rows,evidence = run()
            self.assertIn('core_api\tnf_tables\tEXPORT_SYMBOL_GPL\t',rows)
            self.assertEqual(evidence['modules']['nf_tables']['sha256'],digest)
            for changed in [{'configuration-sha256':'other'},{'source-reference-manifest-sha256':'other'},
                            {'new-module-admission':True},{'modules':{'nf_tables':{'sha256':'changed'}}}]:
                with self.subTest(changed=changed),self.assertRaises(ValueError):run(changed)
            with self.assertRaises(ValueError):run(rows='0x00000000\tcore_api\tvmlinux\tEXPORT_SYMBOL_GPL\t\n')


if __name__ == '__main__': unittest.main()
