import hashlib
from pathlib import Path
import runpy
import tempfile
import unittest

API = runpy.run_path(str(Path(__file__).with_name('prepare.py')))
PATCH = b'--- a/driver.c\n+++ b/driver.c\n@@ -1 +1 @@\n-old\n+new\n'
sha = lambda raw: hashlib.sha256(raw).hexdigest()


class SourcePreparation(unittest.TestCase):
    def fixture(self, root):
        source = root / 'source'
        source.mkdir()
        (source / 'driver.c').write_bytes(b'old\n')
        (source / 'unchanged.c').write_bytes(b'preserved\n')
        patch = root / 'port.patch'
        patch.write_bytes(PATCH)
        before = API['inventory'](source)
        after = {name: row.copy() for name, row in before.items()}
        after['driver.c']['sha256'] = sha(b'new\n')
        lock = {'upstream': {'commit': 'fixture-only'},
                'upstream-inventory-sha256': API['SOURCE']['identity'](before),
                'ported-inventory-sha256': API['SOURCE']['identity'](after),
                'port': {'sha256': sha(PATCH), 'files': {
                    'driver.c': {'before': sha(b'old\n'), 'after': sha(b'new\n')}}}}
        return source, patch, root / 'candidate', lock

    def test_exact_preparation_preserves_inputs_and_unrelated_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, patch, tree, lock = self.fixture(Path(tmp).resolve())
            result = API['prepare'](source, patch, tree, lock)
            self.assertEqual((source / 'driver.c').read_bytes(), b'old\n')
            self.assertEqual((tree / 'driver.c').read_bytes(), b'new\n')
            self.assertEqual((tree / 'unchanged.c').read_bytes(), b'preserved\n')
            self.assertFalse(result['matching-module-qualified'])
            self.assertFalse(result['firmware-assembly-admitted'])
            with self.assertRaisesRegex(ValueError, 'fresh driver'):
                API['prepare'](source, patch, tree, lock)

    def test_changed_unrelated_source_or_patch_is_refused_before_output(self):
        for mutation in ('source', 'patch'):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as tmp:
                source, patch, tree, lock = self.fixture(Path(tmp).resolve())
                (source / 'unchanged.c' if mutation == 'source' else patch).write_bytes(b'changed')
                with self.assertRaises(ValueError):
                    API['prepare'](source, patch, tree, lock)
                self.assertFalse(tree.exists())

    def test_symlink_source_and_wrong_postimage_are_refused(self):
        for mutation in ('symlink', 'postimage'):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as tmp:
                source, patch, tree, lock = self.fixture(Path(tmp).resolve())
                if mutation == 'symlink':
                    (source / 'link.c').symlink_to(source / 'driver.c')
                else:
                    lock['port']['files']['driver.c']['after'] = '0' * 64
                with self.assertRaises(ValueError):
                    API['prepare'](source, patch, tree, lock)


if __name__ == '__main__':
    unittest.main()
