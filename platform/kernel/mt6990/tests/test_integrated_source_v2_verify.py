#!/usr/bin/env python3
"""verify-integrated-source-v2.py admits only the locked complete inventory."""
import runpy
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V = runpy.run_path(str(ROOT / 'tools/verify-integrated-source-v2.py'))


def lock_for(entries):
    return {'source-id': 'mt6990-integrated-source-v2', 'source-entries': len(entries),
            'source-inventory-sha256': V['SOURCE']['identity'](entries),
            'input': {'source-id': 'mt6990-integrated-source-v1', 'source-inventory-sha256': 'v1'},
            'files': {'a.c': {'before': 'x' * 64, 'after': entries['a.c']['sha256']}}}


class VerifyV2(unittest.TestCase):
    def entries(self):
        return {'a.c': {'sha256': '1' * 64, 'mode': 420, 'type': 'file'},
                'b.c': {'sha256': '2' * 64, 'mode': 420, 'type': 'file'}}

    def test_locked_inventory_is_admitted(self):
        e = self.entries()
        r = V['verify'](e, lock_for(e))
        self.assertEqual(r['declared-stage-files'], 1)
        self.assertFalse(r['hardware-qualified'])

    def test_any_other_tree_is_refused(self):
        e = self.entries(); lock = lock_for(e)
        for change in ('content', 'extra', 'mode'):
            t = self.entries()
            if change == 'content': t['b.c']['sha256'] = '3' * 64
            elif change == 'extra': t['c.c'] = {'sha256': '4' * 64, 'mode': 420, 'type': 'file'}
            else: t['b.c']['mode'] = 493
            with self.subTest(change=change), self.assertRaises(ValueError):
                V['verify'](t, lock)


if __name__ == '__main__':
    unittest.main()
