import importlib.util
from pathlib import Path
import tempfile
import unittest

path = Path(__file__).resolve().parents[1] / 'recipe/complete-memory.py'
spec = importlib.util.spec_from_file_location('closure', path)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Closure(unittest.TestCase):
    def test_late_dependency_failure_preserves_generated_tree(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            kernel, donor = root/'kernel', root/'donor'
            kernel.mkdir(); donor.mkdir()
            (kernel/'first.h').write_bytes(b'keep')
            (donor/'first.h').write_bytes(b'new')
            (donor/'last.h').write_bytes(b'wrong')
            lock = {'imports': {'first.h':m.digest(b'new'), 'last.h':m.digest(b'expected')}, 'parents':{}}
            with self.assertRaisesRegex(ValueError, 'unexpected memory dependency'):
                m.complete(kernel, donor, lock, [])
            self.assertEqual((kernel/'first.h').read_bytes(), b'keep')
            self.assertFalse((kernel/'last.h').exists())

    def test_wrong_kbuild_parent_prevents_import(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            kernel, donor = root/'kernel', root/'donor'
            kernel.mkdir(); donor.mkdir()
            (donor/'driver.c').write_bytes(b'driver')
            (kernel/'Kconfig').write_bytes(b'changed')
            lock = {'imports': {'driver.c':m.digest(b'driver')}, 'parents':{'Kconfig':m.digest(b'original')}}
            with self.assertRaisesRegex(ValueError, 'unexpected Kbuild parent'):
                m.complete(kernel, donor, lock, [])
            self.assertFalse((kernel/'driver.c').exists())


if __name__ == '__main__':
    unittest.main()
