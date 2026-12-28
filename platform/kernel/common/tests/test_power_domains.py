"""Power link regressions, including a valid but wrong domain number."""
import copy
import hashlib
from pathlib import Path
import runpy
import struct
import unittest

api = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'tools/check-power-domains.py'))
cells = lambda *x: struct.pack('>' + str(len(x)) + 'I', *x)


class PowerDomains(unittest.TestCase):
    def setUp(self):
        self.binding = b'#define TEST_MSDC 10\n#define TEST_SGMII_TOP 16\n'
        self.tree = {'/': {}, '/pd': {'phandle': cells(42), '#power-domain-cells': cells(1), 'compatible': b'test,power\0'},
                     '/bus': {'status': b'okay\0'}, '/bus/helper': {'compatible': b'test,helper\0', 'power-domains': cells(42, 16)}}
        self.contract = {'version': 1, 'binding-sha256': hashlib.sha256(self.binding).hexdigest(),
                         'provider': {'node': '/pd', 'compatible': 'test,power'},
                         'links': [{'node': '/bus/helper', 'compatible': 'test,helper', 'domain-symbol': 'TEST_SGMII_TOP'}]}

    def test_actual_symbol_not_magic_number(self):
        result = api['verify'](self.tree, self.binding, self.contract)
        self.assertEqual(result[0]['domain-index'], 16)

    def test_other_valid_domain_is_refused(self):
        self.tree['/bus/helper']['power-domains'] = cells(42, 10)
        with self.assertRaisesRegex(ValueError, 'power domain mismatch'):
            api['verify'](self.tree, self.binding, self.contract)

    def test_provider_and_parent_availability(self):
        for path in ['/pd', '/bus', '/bus/helper']:
            with self.subTest(path=path):
                tree = copy.deepcopy(self.tree); tree[path]['status'] = b'disabled\0'
                with self.assertRaises(ValueError): api['verify'](tree, self.binding, self.contract)

    def test_wrong_provider_not_accepted_by_equal_domain_number(self):
        self.tree['/other'] = {'phandle': cells(43)}
        self.tree['/bus/helper']['power-domains'] = cells(43, 16)
        with self.assertRaises(ValueError): api['verify'](self.tree, self.binding, self.contract)

    def test_bad_cells_and_ambiguous_handles(self):
        for value in [b'\x00', cells(42), cells(42, 16, 42, 16)]:
            tree = copy.deepcopy(self.tree); tree['/bus/helper']['power-domains'] = value
            with self.subTest(value=value), self.assertRaises(ValueError): api['verify'](tree, self.binding, self.contract)
        self.tree['/other'] = {'phandle': cells(42)}
        with self.assertRaises(ValueError): api['verify'](self.tree, self.binding, self.contract)

    def test_unknown_symbol_changed_header_duplicate_link(self):
        for change in ['symbol', 'header', 'duplicate', 'empty']:
            contract = copy.deepcopy(self.contract); header = self.binding
            if change == 'symbol': contract['links'][0]['domain-symbol'] = 'UNKNOWN'
            elif change == 'header': header += b'#define CHANGED 2\n'
            elif change == 'duplicate': contract['links'] *= 2
            else: contract['links'] = []
            with self.subTest(change=change), self.assertRaises(ValueError): api['verify'](self.tree, header, contract)


if __name__ == '__main__':
    unittest.main()
