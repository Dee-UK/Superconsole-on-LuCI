"""Invalid CAS metadata must never poison the controller's next startup."""
import dataclasses
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scbuild import core


class CatalogueAdmission(unittest.TestCase):
    def test_read_and_write_share_entry_validation_without_mutating_on_failure(self):
        good = core.CatalogueEntry('signed-fixture', 'a' * 64, 1, 'native-apk', 'fixture')
        with tempfile.TemporaryDirectory(prefix='catalogue-admission-') as td:
            path = Path(td) / 'catalogue.json'
            core.add_catalogue_entry(good, path)
            before = path.read_bytes()
            self.assertEqual(core.load_catalogue(path)[good.id], good)
            for values in ({'id': 'upstream~version'}, {'sha256': 'invalid'},
                           {'format': 'unsupported'}, {'nas_path': '/absolute'},
                           {'nas_path': 'cas/../outside'}):
                with self.subTest(values=values):
                    bad = dataclasses.replace(good, **values)
                    with self.assertRaises(core.ScbuildError):
                        core.add_catalogue_entry(bad, path)
                    self.assertEqual(path.read_bytes(), before)
                    self.assertEqual(core.load_catalogue(path)[good.id], good)

    def test_invalid_entry_does_not_create_a_new_catalogue(self):
        with tempfile.TemporaryDirectory(prefix='catalogue-admission-') as td:
            path = Path(td) / 'absent.json'
            bad = core.CatalogueEntry('upstream~version', 'a' * 64, 1, 'native-apk', 'fixture')
            with self.assertRaises(core.ScbuildError):
                core.add_catalogue_entry(bad, path)
            self.assertFalse(path.exists())


if __name__ == '__main__':
    unittest.main()
