#!/usr/bin/env python3
"""Exact source boundary and non-destructive failure tests."""
import hashlib
from pathlib import Path
import runpy
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]/'nft'
API = runpy.run_path(str(BASE/'prepare-route.py'))
sha = lambda b: hashlib.sha256(b).hexdigest()


class RouteSource(unittest.TestCase):
    def test_explicit_boundary_preserves_call_arguments(self):
        text = '#include <linux/netfilter.h>\nfib_lookup(nft_net(pkt), &flow, &result, flags);\n'
        after = API['transform'](text)
        self.assertIn('sc_fib4_lookup54(nft_net(pkt), &flow, &result, flags);', after)
        self.assertNotIn('\nfib_lookup(', after)
        with self.assertRaises(ValueError): API['transform'](after)
        with self.assertRaises(ValueError): API['transform'](text+text)

    def test_all_source_inputs_checked_before_writing(self):
        for change in ['before', 'after', 'header', 'existing', 'symlink']:
            with self.subTest(change=change), tempfile.TemporaryDirectory() as d:
                root = Path(d).resolve(); p = root/API['SOURCE']; p.parent.mkdir(parents=True)
                text = '#include <linux/netfilter.h>\nfib_lookup(nft_net(pkt), a, b, c);\n'; p.write_text(text)
                lock = {'version': 1, 'source': API['SOURCE'], 'source-before-sha256': sha(text.encode()),
                        'source-after-sha256': sha(API['transform'](text).encode()),
                        'header-sha256': sha((BASE/'route_view54.h').read_bytes())}
                if change in ['before', 'after', 'header']:
                    key = {'before': 'source-before-sha256', 'after': 'source-after-sha256', 'header': 'header-sha256'}[change]
                    lock[key] = '0'*64
                h = root/API['HEADER']
                if change == 'existing': h.write_text('unique header')
                if change == 'symlink': h.symlink_to('missing-header')
                original = p.read_bytes()
                with self.assertRaises(ValueError): API['prepare'](root, lock)
                self.assertEqual(p.read_bytes(), original)
                if change == 'existing': self.assertEqual(h.read_text(), 'unique header')


if __name__ == '__main__': unittest.main()
