#!/usr/bin/env python3
"""Negative source boundary checks, independent of private donor availability."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('modem', Path(__file__).resolve().parents[1]/'recipe/reconcile-modem.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Boundaries(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root/'drivers').mkdir()
        (self.root/'drivers/a.c').write_bytes(b'unchanged')
        self.lock = {'scope':['drivers'], 'files':{'drivers/a.c':{'sha256':m.digest(b'unchanged')}}}

    def test_exact_inventory(self):
        self.assertEqual(m.validate(self.root,self.lock), {'drivers/a.c':b'unchanged'})

    def test_unexpected_file(self):
        (self.root/'drivers/extra.c').touch()
        with self.assertRaises(ValueError): m.validate(self.root,self.lock)

    def test_missing_file(self):
        (self.root/'drivers/a.c').unlink()
        with self.assertRaises(ValueError): m.validate(self.root,self.lock)

    def test_changed_file(self):
        (self.root/'drivers/a.c').write_bytes(b'changed')
        with self.assertRaises(ValueError): m.validate(self.root,self.lock)

    def test_symlink_file(self):
        (self.root/'drivers/a.c').unlink()
        (self.root/'drivers/a.c').symlink_to('/dev/null')
        with self.assertRaises(ValueError): m.validate(self.root,self.lock)

    def test_symlink_parent(self):
        (self.root/'alias').symlink_to(self.root/'drivers')
        with self.assertRaises(ValueError): m.checked_path(self.root,'alias/a.c')

    def test_escape(self):
        for name in ('../a','/tmp/a','drivers/../a','drivers//a'):
            with self.subTest(name=name), self.assertRaises(ValueError): m.checked_path(self.root,name)

    def test_late_input_failure_preserves_earlier_file(self):
        (self.root/'drivers/z.c').write_bytes(b'wrong')
        self.lock['files']['drivers/z.c']={'sha256':m.digest(b'expected')}
        with self.assertRaises(ValueError): m.reconcile(self.root,self.lock)
        self.assertEqual((self.root/'drivers/a.c').read_bytes(),b'unchanged')


if __name__ == '__main__': unittest.main()
