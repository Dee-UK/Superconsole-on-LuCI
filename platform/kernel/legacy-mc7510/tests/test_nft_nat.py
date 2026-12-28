#!/usr/bin/env python3
"""Actual bridge-core snapshot, unwind and retirement regressions."""
from pathlib import Path
import runpy
import unittest

BASE = Path(__file__).resolve().parents[1]/'nft/nat'
API = runpy.run_path(str(BASE/'check-bridge.py'))


class NATBridge(unittest.TestCase):
    def test_sanitized_ownership_and_unsafe_variants(self):
        report = API['check']()
        self.assertEqual(report['markers'][-1], 'NAT_BRIDGE_ALL_PASS')
        self.assertEqual(report['unsafe-mutations-rejected'], 6)
        self.assertFalse(report['real-Linux-NAT-registry-qualified'])
        self.assertFalse(report['new-module-admission'])


if __name__ == '__main__': unittest.main()
