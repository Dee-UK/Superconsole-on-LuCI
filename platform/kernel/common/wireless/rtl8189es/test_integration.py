"""Protect source identity, selection dependencies and unrelated kernel sources."""
import copy
import json
from pathlib import Path
import runpy
import tempfile
import unittest

BASE = Path(__file__).resolve().parent
API = runpy.run_path(str(BASE / 'install-tree.py'))
SOURCE = API['SOURCE']


class Integration(unittest.TestCase):
    def fixture(self, root):
        tree, driver = root / 'linux', root / 'driver'
        tree.mkdir();driver.mkdir()
        (tree / 'preserve').write_text('kernel input\n')
        (tree / 'parent').write_text('before\n')
        (driver / 'driver.c').write_text('driver input\n')
        (driver / 'Kconfig').write_text('old USB selection\n')
        lock = {'linux-input-inventory-sha256': SOURCE['identity'](SOURCE['inventory'](tree)),
                'driver-input-inventory-sha256': SOURCE['identity'](API['API']['inventory'](driver)),
                'selection-kconfig-sha256': SOURCE['digest']((BASE / 'selection.Kconfig').read_bytes()),
                'parents': {'parent': {'before': SOURCE['digest'](b'before\n'),
                    'after': SOURCE['digest'](b'after\n'), 'anchor': 'before', 'replacement': 'after'}}}
        expected = SOURCE['inventory'](tree)
        expected['parent'] = {**expected['parent'], 'sha256': SOURCE['digest'](b'after\n')}
        for name, row in API['API']['inventory'](driver).items():
            expected[API['PREFIX'] + '/' + name] = {'type': 'file', 'sha256': row['sha256'], 'mode': 0o644}
        expected[API['PREFIX'] + '/Kconfig']['sha256'] = lock['selection-kconfig-sha256']
        lock['linux-output-inventory-sha256'] = SOURCE['identity'](expected)
        return tree, driver, lock

    def test_integrated_selection_and_unrelated_source_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree, driver, lock = self.fixture(Path(tmp))
            original = SOURCE['inventory'](driver)
            receipt = API['install'](tree, driver, lock)
            self.assertEqual(SOURCE['inventory'](driver), original)
            self.assertEqual((tree / 'preserve').read_text(), 'kernel input\n')
            selected = (tree / API['PREFIX'] / 'Kconfig').read_text()
            self.assertIn('depends on MMC && CFG80211 && FW_LOADER', selected)
            self.assertNotIn('depends on USB', selected)
            self.assertFalse(receipt['firmware-assembly-admitted'])
            before = SOURCE['inventory'](tree)
            with self.assertRaises(ValueError):API['install'](tree, driver, lock)
            self.assertEqual(SOURCE['inventory'](tree), before)

    def test_any_source_drift_or_stale_pin_refused_before_writes(self):
        for mutation in ('linux', 'driver', 'postimage', 'selection', 'symlink', 'complete-output'):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as tmp:
                tree, driver, lock = self.fixture(Path(tmp))
                if mutation == 'linux':(tree / 'preserve').write_text('modified')
                if mutation == 'driver':(driver / 'driver.c').write_text('modified')
                if mutation == 'postimage':lock['parents']['parent']['after'] = '0' * 64
                if mutation == 'complete-output':lock['linux-output-inventory-sha256'] = '0' * 64
                if mutation == 'selection':lock['selection-kconfig-sha256'] = '0' * 64
                if mutation == 'symlink':
                    (tree / 'drivers').symlink_to(driver, target_is_directory=True)
                    lock['linux-input-inventory-sha256'] = SOURCE['identity'](SOURCE['inventory'](tree))
                before = SOURCE['inventory'](tree)
                with self.assertRaises(ValueError):API['install'](tree, driver, lock)
                self.assertEqual(SOURCE['inventory'](tree), before)


class CompletePreparationChain(unittest.TestCase):
    def fixture(self, root):
        (root / 'eeprom.c').write_bytes(b'after\n')
        (root / 'unrelated.c').write_bytes(b'unchanged\n')
        current = SOURCE['inventory'](root)
        intermediate = copy.deepcopy(current)
        intermediate['eeprom.c']['sha256'] = SOURCE['digest'](b'before\n')
        rows = {'eeprom.c': {'before': intermediate['eeprom.c']['sha256'], 'after': current['eeprom.c']['sha256']}}
        lock = {'linux-input-inventory-sha256': 'a' * 64, 'driver-input-inventory-sha256': 'b' * 64,
                'linux-output-inventory-sha256': SOURCE['identity'](intermediate),
                'linux-with-native-eeprom-inventory-sha256': SOURCE['identity'](current),
                'linux-output-entries': len(current), 'parents': {}, 'selection-kconfig-sha256': 'c' * 64}
        rtl = {k: lock[k] for k in ['linux-input-inventory-sha256', 'driver-input-inventory-sha256',
                                   'linux-output-inventory-sha256', 'parents', 'selection-kconfig-sha256']}
        wireless = {'version': 1, 'soc': 'mt6990', 'property': 'mediatek,eeprom-firmware', 'files': rows,
            'legacy-source-selection-unchanged': True, 'default-eeprom-minimum-size-checked': True,
            'hardware-qualified': False, 'deployment-authorised': False}
        return rtl, wireless, lock, {'sources': {'mt6990': rows}}

    def test_exact_complete_chain_and_undeclared_change_controls(self):
        verify = runpy.run_path(str(BASE / 'verify-kernel-source.py'))['verify']
        for mutation in ('none', 'unrelated-source', 'receipt', 'resealed-extra-source'):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp);rtl, wireless, lock, sources = self.fixture(root)
                if mutation == 'unrelated-source':(root / 'unrelated.c').write_bytes(b'changed')
                if mutation == 'receipt':wireless['soc'] = 'other'
                if mutation == 'resealed-extra-source':
                    (root / 'extra.c').write_bytes(b'undeclared')
                    rows = SOURCE['inventory'](root)
                    lock['linux-output-entries'] = len(rows)
                    lock['linux-with-native-eeprom-inventory-sha256'] = SOURCE['identity'](rows)
                before = SOURCE['inventory'](root)
                if mutation == 'none':
                    result = verify(root, rtl, wireless, lock, sources)
                    self.assertFalse(result['undeclared-source-changes'])
                else:
                    with self.assertRaises(ValueError):verify(root, rtl, wireless, lock, sources)
                self.assertEqual(SOURCE['inventory'](root), before)


if __name__ == '__main__':unittest.main()
