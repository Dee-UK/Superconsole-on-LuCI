#!/usr/bin/env python3
"""Strict patch/input admission; no target transport or vendor source fixture."""
import copy
import hashlib
from pathlib import Path
import runpy
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]/'nft'
API = runpy.run_path(str(BASE/'prepare-sets.py'))
sha = lambda b: hashlib.sha256(b).hexdigest()
PATCH = b'--- a/net/a.c\n+++ b/net/a.c\n@@ -1,2 +1,2 @@\n before\n-old\n+new\n'


class SetSource(unittest.TestCase):
    def test_exact_context_and_relocation(self):
        out, names = API['apply']({'net/a.c': 'before\nold\n'}, PATCH)
        self.assertEqual(out, {'net/a.c': 'before\nnew\n'})
        self.assertEqual(names, {'net/a.c'})
        out, _ = API['apply']({'net/a.c': 'extra\nbefore\nold\n'}, PATCH)
        self.assertEqual(out['net/a.c'], 'extra\nbefore\nnew\n')

    def test_no_fuzz_or_ambiguous_context(self):
        for text in ['before \nold\n', 'before\ndifferent\n',
                     'extra\nbefore\nold\nbefore\nold\n']:
            with self.assertRaises(ValueError): API['apply']({'net/a.c': text}, PATCH)

    def test_path_inventory_and_creation(self):
        new = b'--- /dev/null\n+++ b/net/new.c\n@@ -0,0 +1 @@\n+new\n'
        self.assertEqual(API['apply']({'net/new.c': None}, new)[0], {'net/new.c': 'new\n'})
        for text in [new.replace(b'net/new.c', b'../escape'),
                     new.replace(b'net/new.c', b'/absolute'),
                     PATCH.replace(b'+++ b/net/a.c', b'+++ b/net/renamed.c'), PATCH+PATCH]:
            with self.assertRaises(ValueError): API['apply']({'net/a.c': 'before\nold\n'}, text)
        with self.assertRaises(ValueError): API['apply']({'net/new.c': 'unique'}, new)

    def test_ranges_and_truncation(self):
        for patch in [PATCH.rsplit(b'\n', 2)[0]+b'\n',
                      PATCH.replace(b'-1,2', b'-1,3'),
                      PATCH.replace(b'+1,2', b'+1,1'),
                      PATCH.replace(b'@@ -1,2 +1,2 @@', b'@@ bad @@'),
                      PATCH.replace(b'@@ -1,2 +1,2 @@', b'@@ -1,0 +1,0 @@')]:
            with self.assertRaises(ValueError): API['apply']({'net/a.c': 'before\nold\n'}, patch)

    def test_later_stage_failure_never_writes_earlier_stage(self):
        for failure in ['second-patch', 'postimage', 'new-file', 'source', 'namespace']:
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as d:
                root = Path(d).resolve(); src = root/'src'; (src/'net').mkdir(parents=True)
                patches = root/'patches'; patches.mkdir()
                original = b'before\nold\n'; (src/'net/a.c').write_bytes(original)
                nextpatch = b'--- /dev/null\n+++ b/net/new.c\n@@ -0,0 +1 @@\n+new\n'
                (patches/'first.patch').write_bytes(PATCH); (patches/'second.patch').write_bytes(nextpatch)
                lock = {'version': 1, 'namespace-source-lock-sha256': sha((BASE/'namespace-source.lock.json').read_bytes()),
                        'inputs': {'net/a.c': sha(original), 'net/new.c': None},
                        'stages': [{'patch': 'first.patch', 'patch-sha256': sha(PATCH),
                                    'files': {'net/a.c': {'before': sha(original), 'after': sha(b'before\nnew\n')}}},
                                   {'patch': 'second.patch', 'patch-sha256': sha(nextpatch),
                                    'files': {'net/new.c': {'before': None, 'after': sha(b'new\n')}}}]}
                if failure == 'second-patch': lock['stages'][1]['patch-sha256'] = '0'*64
                if failure == 'postimage': lock['stages'][1]['files']['net/new.c']['after'] = '0'*64
                if failure == 'new-file': (src/'net/new.c').write_text('unique')
                if failure == 'source': (src/'net/a.c').write_text('unique')
                if failure == 'namespace': lock['namespace-source-lock-sha256'] = '0'*64
                before = {str(p.relative_to(src)): p.read_bytes() for p in src.rglob('*') if p.is_file()}
                with self.assertRaises(ValueError): API['prepare'](src, patches, lock)
                self.assertEqual(before, {str(p.relative_to(src)): p.read_bytes() for p in src.rglob('*') if p.is_file()})


if __name__ == '__main__': unittest.main()
