#!/usr/bin/env python3
"""RGB consumer admission requires its matching native module closure."""
import json
from pathlib import Path
import runpy
import unittest

BASE = Path(__file__).resolve().parents[1]
API = runpy.run_path(str(BASE / 'tools/feature-manifest.py'))


class NativeRGB(unittest.TestCase):
    def test_candidate_pins_implemented_catalogue_without_changing_frozen_base(self):
        profile = json.loads((BASE / 'features/profiles/e5-rgb-candidate.json').read_text())
        self.assertEqual(API['profile_catalogue'](profile).name, 'catalogue-v7.json')
        self.assertEqual(profile['features']['led-strip']['selection'], 'selected')
        frozen = json.loads((BASE / 'features/profiles/e5-combined-6.json').read_text())
        self.assertEqual(frozen['catalogue']['file'], 'catalogue-v6.json')
        self.assertNotEqual(frozen['features']['led-strip']['selection'], 'selected')

    def report(self, soc, *, selected=True, missing=False):
        feature = json.loads((BASE / 'features/catalogue-v7.json').read_text())['features']['led-strip']
        config = {'CONFIG_SPI': 'y', 'CONFIG_LEDS_CLASS': 'y',
                  'CONFIG_LEDS_CLASS_MULTICOLOR': 'm',
                  'CONFIG_LEDS_SPI_RGB_CHAIN': 'm' if selected else 'n'}
        modules = [{'name': 'led-class-multicolor', 'path': 'led-class-multicolor.ko',
                    'sha256': 'a' * 64, 'depends': []}]
        if not missing:
            modules.append({'name': 'leds-spi-rgb-chain', 'path': 'leds-spi-rgb-chain.ko',
                            'sha256': 'b' * 64, 'depends': ['led-class-multicolor']})
        return API['resolve']({'features': {'led-strip': feature}},
            {'device': 'fixture', 'soc': soc, 'features': {'led-strip': {
                'selection': 'selected' if selected else 'not-selected', 'alpha-required': False}}},
            config, {'kernel_release': 'fixture', 'modules': modules})['features']['led-strip']

    def test_both_families_publish_exact_native_module_requirements(self):
        for soc in ('mt6890', 'mt6990'):
            with self.subTest(soc=soc):
                r = self.report(soc)
                self.assertTrue(r['configuration-requirements-met'])
                self.assertEqual({m['path'] for m in r['required-modules']},
                    {'led-class-multicolor.ko', 'leds-spi-rgb-chain.ko'})

    def test_missing_selected_driver_is_not_firmware_admissible(self):
        with self.assertRaisesRegex(ValueError, 'module absent'):
            self.report('mt6890', missing=True)

    def test_shared_spi_and_multicolor_do_not_select_rgb_controller(self):
        r = self.report('mt6990', selected=False, missing=True)
        self.assertEqual(r['state'], 'not-selected')
        self.assertTrue(r['configuration-requirements-met'])


if __name__ == '__main__':
    unittest.main()
