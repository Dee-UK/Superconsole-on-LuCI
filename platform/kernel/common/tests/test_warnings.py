import copy
from pathlib import Path
import runpy
import unittest

m = runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/check-warnings.py'))
LINE = "/work/source/linux/drivers/example.c:12:3: warning: conversion may change value [-Wconversion]\n"


class Warnings(unittest.TestCase):
    def setUp(self):
        counts, rows = m['parse'](LINE)
        self.baseline = {'schema': 1, 'profiles': {'fixture': {'counts': dict(counts)}}, 'warnings': rows}

    def test_line_column_and_compile_order_do_not_change_identity(self):
        changed = LINE.replace(':12:3:', ':1234:9:')
        self.assertTrue(m['compare']('CC fixture.o\n'+changed, self.baseline, 'fixture')['passed'])

    def test_new_message_path_option_and_duplicate_are_findings(self):
        for log in (LINE*2, LINE.replace('example.c', 'other.c'), LINE.replace('change value', 'lose sign'),
                    LINE.replace('-Wconversion', '-Wsign-conversion')):
            with self.subTest(log=log): self.assertFalse(m['compare'](log, self.baseline, 'fixture')['passed'])

    def test_removed_diagnostics_are_reported(self):
        result = m['compare']('', self.baseline, 'fixture')
        self.assertTrue(result['passed']); self.assertEqual(len(result['removed-or-decreased']), 1)

    def test_unknown_diagnostic_and_outside_source_refused(self):
        for log in ('cc1: warning: unclassified warning\n', LINE.replace('/work/source/linux/', '/unknown/'),
                    LINE.replace('/work/source/linux/', '../other/')):
            with self.assertRaises(ValueError): m['parse'](log)

    def test_tampered_baseline_identity_and_count_refused(self):
        for value in (0, -1, '1', True):
            baseline = copy.deepcopy(self.baseline)
            ident = next(iter(baseline['warnings'])); baseline['profiles']['fixture']['counts'][ident] = value
            with self.assertRaises(ValueError): m['compare'](LINE, baseline, 'fixture')
        baseline = copy.deepcopy(self.baseline); next(iter(baseline['warnings'].values()))['message'] = 'changed'
        with self.assertRaises(ValueError): m['compare'](LINE, baseline, 'fixture')


if __name__ == '__main__': unittest.main()
