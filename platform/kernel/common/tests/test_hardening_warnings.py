#!/usr/bin/env python3
"""A previously removed SSPM warning must not re-enter subsequent quality cohorts."""
import json
from pathlib import Path
import runpy
import unittest

ROOT=Path(__file__).resolve().parents[4]
COMMON=Path(__file__).resolve().parents[1]
API=runpy.run_path(str(COMMON/'reserved-memory/qualify-hardening.py'))
WARN=runpy.run_path(str(COMMON/'tools/check-warnings.py'))


class AcceptedWarningCeiling(unittest.TestCase):
    def test_accepted_counts_and_fixed_warning_regression(self):
        raw=(ROOT/'qualification/kernel/compiler-warnings-v1.json').read_bytes()
        pins=json.loads((COMMON/'reserved-memory/hardening-warning-reference.json').read_text())
        for profile,count in [('e5-250ma-swconfig',442),('y5-210mu',414)]:
            ceiling,record=API['warning_ceiling'](raw,profile)
            self.assertEqual(sum(ceiling['profiles'][profile]['counts'].values()),count)
            def log(counts):
                return '\n'.join((ceiling['warnings'][k]['path']+':1: warning: '+ceiling['warnings'][k]['message'])
                    for k,n in counts.items() for _ in range(n))
            accepted=log(ceiling['profiles'][profile]['counts'])
            self.assertTrue(WARN['compare'](accepted,ceiling,profile)['passed'])
            self.assertFalse(WARN['compare'](accepted+'\n'+log(pins['profiles'][profile]['removed-counts']),ceiling,profile)['passed'])

    def test_unknown_baseline_is_refused(self):
        with self.assertRaises(ValueError):API['warning_ceiling'](b'{}','y5-210mu')


if __name__=='__main__':unittest.main()
