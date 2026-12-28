#!/usr/bin/env python3
import runpy
from pathlib import Path
import unittest

api = runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/merge-config-policy.py'))

class Policy(unittest.TestCase):
    def test_order_and_disabled_values_canonical(self):
        raw = api['merge']([b'CONFIG_Z=y\n# CONFIG_A is not set\n', b'CONFIG_B=m\n'])
        self.assertEqual(raw, b'# CONFIG_A is not set\nCONFIG_B=m\nCONFIG_Z=y\n')

    def test_unchanged_duplicate_between_fragments_is_unambiguous(self):
        self.assertEqual(api['merge']([b'CONFIG_A=y\n']*2), b'CONFIG_A=y\n')

    def test_conflict_refused_without_explicit_symbol(self):
        with self.assertRaisesRegex(ValueError, 'explicit override'):
            api['merge']([b'CONFIG_A=y\n', b'CONFIG_A=m\n'])

    def test_release_override_does_not_relax_other_settings(self):
        first = b'CONFIG_LOCALVERSION="-first"\nCONFIG_A=y\n'
        self.assertIn(b'CONFIG_LOCALVERSION="-second"', api['merge']([first, b'CONFIG_LOCALVERSION="-second"\n'], ['CONFIG_LOCALVERSION']))
        with self.assertRaises(ValueError):
            api['merge']([first, b'CONFIG_A=m\n'], ['CONFIG_LOCALVERSION'])

    def test_duplicate_inside_fragment_still_refused(self):
        with self.assertRaisesRegex(ValueError, 'duplicate Kconfig'):
            api['merge']([b'CONFIG_A=y\nCONFIG_A=m\n'], ['CONFIG_A'])

if __name__ == '__main__':
    unittest.main()
