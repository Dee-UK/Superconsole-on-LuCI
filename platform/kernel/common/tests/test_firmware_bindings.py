import copy
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[2]
tool = runpy.run_path(str(ROOT/'common/tools/prepare-firmware-bindings.py'))
fdt = runpy.run_path(str(ROOT/'mt6890/tests/test_dsa_dt.py'))['fdt']


class FirmwareBindings(unittest.TestCase):
    def setUp(self):
        self.nodes = {'/': {'model': b'unknown board\0'}}
        self.rows = []
        for n, (prop, compatible) in enumerate(tool['PROVIDERS'].items()):
            self.nodes['/provider@'+str(n)] = {'compatible': compatible.encode()+b'\0', 'private-calibration': bytes([n])}
            self.rows.append({'compatible': compatible, 'property': prop, 'enabled': n != 1})
        self.contract = {'version': 1, 'bindings': self.rows}

    def test_exact_delta_and_no_board_name_dependency(self):
        before = fdt(self.nodes)
        resolved = tool['resolve'](before, self.contract)
        after = copy.deepcopy(self.nodes)
        for row in resolved:
            if row['enabled']:
                after[row['node']][row['property']] = b''
        tool['validate'](before, fdt(after), resolved)
        after['/']['model'] = b'changed\0'
        with self.assertRaises(ValueError):
            tool['validate'](before, fdt(after), resolved)

    def test_missing_duplicate_disabled_provider(self):
        for case in ('missing', 'duplicate', 'disabled', 'preselected'):
            with self.subTest(case=case):
                nodes = copy.deepcopy(self.nodes)
                if case == 'missing': del nodes['/provider@0']
                if case == 'duplicate': nodes['/extra'] = dict(nodes['/provider@0'])
                if case == 'disabled': nodes['/provider@0']['status'] = b'disabled\0'
                if case == 'preselected': nodes['/provider@0'][self.rows[0]['property']] = b''
                with self.assertRaises(ValueError): tool['resolve'](fdt(nodes), self.contract)

    def test_invalid_selection_contracts(self):
        for case in ('version', 'missing', 'duplicate', 'unknown', 'mismatched', 'not-boolean'):
            with self.subTest(case=case):
                contract = copy.deepcopy(self.contract)
                if case == 'version': contract['version'] = 2
                if case == 'missing': contract['bindings'].pop()
                if case == 'duplicate': contract['bindings'][1] = dict(contract['bindings'][0])
                if case == 'unknown': contract['bindings'][0]['property'] = 'unknown,action'
                if case == 'mismatched': contract['bindings'][0]['compatible'] = 'unknown,provider'
                if case == 'not-boolean': contract['bindings'][0]['enabled'] = 1
                with self.assertRaises(ValueError): tool['resolve'](fdt(self.nodes), contract)

    def test_non_boolean_value_and_unselected_property_refused(self):
        before = fdt(self.nodes)
        selections = tool['resolve'](before, self.contract)
        after = copy.deepcopy(self.nodes)
        for row in selections:
            if row['enabled']: after[row['node']][row['property']] = b''
        for n, value in ((0, b'1'), (1, b'')):
            changed = copy.deepcopy(after)
            changed['/provider@'+str(n)][self.rows[n]['property']] = value
            with self.assertRaises(ValueError): tool['validate'](before, fdt(changed), selections)


if __name__ == '__main__': unittest.main()
