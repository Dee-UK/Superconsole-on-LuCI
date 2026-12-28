import json
from pathlib import Path
import runpy
import tempfile
import unittest

API = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'tools/verify-module-build-cache.py'))


class ModuleBuildCache(unittest.TestCase):
    def fixture(self, root):
        source, output = root / 'source', root / 'output'
        source.mkdir()
        (source / 'native.c').write_bytes(b'qualified source\n')
        output.mkdir()
        for name in API['REQUIRED']:
            p = output / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b'synthetic generated fixture\n')
        (output / '.config').write_text('CONFIG_MODULES=y\nCONFIG_MODVERSIONS=y\n')
        (output / 'include/config/kernel.release').write_text('6.18.44-test\n')
        (output / 'include/generated/utsrelease.h').write_text('#define UTS_RELEASE "6.18.44-test"\n')
        source_id = API['SOURCE']['identity'](API['SOURCE']['inventory'](source))
        receipt = root / 'source.json'
        receipt.write_text(json.dumps({'composed_inventory_sha256': source_id}))
        origin = {'status': 'succeeded', 'clean-source': True, 'independently-archived': True,
                  'job': 'native-fixture', 'source-commit': 'a' * 40,
                  'worker-definition-sha256': 'b' * 64}
        manifest = {'version': 1, 'scope': 'native-generated-module-build-input',
                    'origin': origin, 'source-inventory-sha256': source_id,
                    'files': API['SOURCE']['inventory'](output), 'kernel-release': '6.18.44-test'}
        cohort = {'cohort-id': 'synthetic-native', 'kernel-release': '6.18.44-test',
                  'build': {'id': origin['job'], 'source-commit': origin['source-commit'],
                            'worker-definition-sha256': origin['worker-definition-sha256']},
                  'artifacts': {name: API['sha'](path.read_bytes()) for name, path in {
                      'source-composition.json': receipt, 'kernel.config': output / '.config',
                      'Module.symvers': output / 'Module.symvers'}.items()}}
        return source, output, receipt, manifest, cohort

    def test_complete_cache_verification_does_not_admit_modules(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = self.fixture(Path(tmp).resolve())
            result = API['verify'](*args)
            self.assertFalse(result['new-module-admission'])
            self.assertFalse(result['firmware-assembly-admitted'])
            self.assertTrue(result['subsequent-module-crc-and-source-verification-required'])

    def test_changed_generated_file_or_native_source_is_refused(self):
        for target in ('source', 'generated'):
            with self.subTest(target=target), tempfile.TemporaryDirectory() as tmp:
                args = self.fixture(Path(tmp).resolve())
                p = args[0] / 'native.c' if target == 'source' else args[1] / 'include/generated/autoconf.h'
                p.write_bytes(b'changed')
                with self.assertRaises(ValueError):
                    API['verify'](*args)

    def test_origin_mismatch_and_missing_generated_context_are_refused(self):
        for target in ('origin', 'missing'):
            with self.subTest(target=target), tempfile.TemporaryDirectory() as tmp:
                args = self.fixture(Path(tmp).resolve())
                if target == 'origin':
                    args[3]['origin']['source-commit'] = 'c' * 40
                else:
                    (args[1] / 'Makefile').unlink()
                    args[3]['files'] = API['SOURCE']['inventory'](args[1])
                with self.assertRaises(ValueError):
                    API['verify'](*args)

    def test_unversioned_context_and_wrong_release_header_are_refused(self):
        for target in ('unversioned', 'release'):
            with self.subTest(target=target), tempfile.TemporaryDirectory() as tmp:
                source, output, receipt, manifest, cohort = self.fixture(Path(tmp).resolve())
                if target == 'unversioned':
                    (output / '.config').write_text('CONFIG_MODULES=y\n# CONFIG_MODVERSIONS is not set\n')
                    cohort['artifacts']['kernel.config'] = API['sha']((output / '.config').read_bytes())
                else:
                    (output / 'include/generated/utsrelease.h').write_text('#define UTS_RELEASE "other"\n')
                manifest['files'] = API['SOURCE']['inventory'](output)
                with self.assertRaises(ValueError):
                    API['verify'](source, output, receipt, manifest, cohort)


if __name__ == '__main__':
    unittest.main()
