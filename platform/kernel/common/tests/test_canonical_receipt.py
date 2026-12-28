#!/usr/bin/env python3
import runpy
from pathlib import Path
import unittest

api = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'tools/canonicalize-test-receipt.py'))


class CanonicalReceipt(unittest.TestCase):
    def test_only_timing_varies_all_other_evidence_preserved(self):
        base = '.....\n-----------------\nRan 5 tests in {}s\n\nOK\n'
        one, policy = api['canonicalize'](base.format('0.005'))
        two, other = api['canonicalize'](base.format('12.345'))
        self.assertEqual(one, two)
        self.assertEqual(policy, other)
        self.assertEqual(policy['tests'], 5)
        changed, _ = api['canonicalize'](base.replace('.....', 'different test evidence').format('0.005'))
        self.assertNotEqual(one, changed)
        singular, _ = api['canonicalize']('Ran 1 test in 0.005s\n\nOK\n')
        self.assertIn('Ran 1 test (', singular)

    def test_failure_skip_zero_and_ambiguous_summaries_refused(self):
        for text in ['Ran 5 tests in 0.005s\n\nFAILED (failures=1)\n',
                     'Ran 5 tests in 0.005s\n\nOK (skipped=1)\n',
                     'Ran 0 tests in 0.005s\n\nOK\n',
                     'Ran 5 tests in 0.005s\nRan 5 tests in 0.006s\n\nOK\n',
                     'Traceback (most recent call last)\nRan 5 tests in 0.005s\n\nOK\n']:
            with self.subTest(text=text), self.assertRaises(ValueError):
                api['canonicalize'](text)


if __name__ == '__main__':
    unittest.main()
