#!/usr/bin/env python3
"""Direct API-source installation must not overwrite or activate kernel inputs."""
import hashlib
from pathlib import Path
import runpy
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]/'boot-control'
API = runpy.run_path(str(BASE/'prepare-native.py'))


class NativeBootControl(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve(); self.dest = self.root/'drivers/nvmem'
        self.dest.mkdir(parents=True)
        for name in ['Makefile', 'Kconfig', '.config', 'board.dts']:
            (self.dest/name).write_text('original unselected input\n')
        self.original = {p.name: p.read_bytes() for p in self.dest.iterdir()}

    def test_owned_sources_only_and_no_selection(self):
        result = API['prepare'](self.root)
        self.assertEqual(set(result['source-sha256']), set(API['FILES']))
        for name in API['FILES']:
            self.assertEqual((self.dest/name).read_bytes(), (BASE/name).read_bytes())
            self.assertEqual(result['source-sha256'][name], hashlib.sha256((BASE/name).read_bytes()).hexdigest())
        for name, raw in self.original.items(): self.assertEqual((self.dest/name).read_bytes(), raw)
        self.assertFalse(result['Kconfig-Makefile-config-or-DT-changed'])
        self.assertFalse(result['NAND-source-or-MTD-flags-changed'])
        with self.assertRaises(ValueError): API['prepare'](self.root)

    def test_every_existing_destination_refused_before_first_write(self):
        for name in API['FILES']:
            path = self.dest/name; path.write_bytes(b'preserve')
            with self.subTest(name=name), self.assertRaises(ValueError): API['prepare'](self.root)
            self.assertEqual(path.read_bytes(), b'preserve')
            self.assertEqual(set(p.name for p in self.dest.iterdir()), set(self.original)|{name})
            path.unlink()

    def test_dangling_link_and_missing_source_directory_refused(self):
        p = self.dest/API['FILES'][-1]; p.symlink_to(self.root/'missing')
        with self.assertRaises(ValueError): API['prepare'](self.root)
        self.assertEqual(set(q.name for q in self.dest.iterdir()), set(self.original)|{p.name})
        p.unlink(); (self.dest/'Makefile').unlink()
        with self.assertRaises(ValueError): API['prepare'](self.root)

    def test_linked_parent_refused_without_changing_destination(self):
        other = self.root/'other'; other.mkdir()
        (other/'Makefile').write_text('original\n')
        linkroot = self.root/'linkroot'; linkroot.mkdir(); (linkroot/'drivers').symlink_to(self.root)
        # root/nvmem points at another ordinary source directory through that parent.
        (self.root/'nvmem').symlink_to(other)
        with self.assertRaises(ValueError): API['prepare'](linkroot)
        self.assertEqual(list(other.iterdir()), [other/'Makefile'])


if __name__ == '__main__': unittest.main()
