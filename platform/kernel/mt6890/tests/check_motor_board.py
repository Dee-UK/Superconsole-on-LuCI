#!/usr/bin/env python3
"""Check the opt-in motor board delta and the actual full producer outputs."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import struct
import unittest

ROOT = Path(__file__).resolve().parents[4]
KERNEL = ROOT / 'platform/kernel'
PROPS = runpy.run_path(str(KERNEL / 'common/tools/fdt.py'))['properties']
ARTIFACTS = None


class MotorBoard(unittest.TestCase):
    def test_declared_delta_preserves_rgb_and_power_contract(self):
        base = json.loads((KERNEL / 'mt6890/dts/e5-native-rgb-board.contract.json').read_text())
        motor = json.loads((KERNEL / 'mt6890/dts/e5-native-motor-board.contract.json').read_text())
        for field in ('version', 'input-sha256', 'delete', 'set', 'forbid-embedded-unit-identity'):
            self.assertEqual(motor[field], base[field])
        self.assertEqual(motor['create-nodes'][:-1], base['create-nodes'])
        self.assertEqual(motor['require'][:len(base['require'])], base['require'])
        node = motor['create-nodes'][-1]
        self.assertEqual(node['node'], '/antenna-stepper')
        values = {p['property']: bytes.fromhex(p['value-hex']) for p in node['properties']}
        self.check_values(values, struct.pack('>I', 2))

    def check_values(self, values, phandle):
        self.assertEqual(values['compatible'], b'superconsole,gpio-phase-stepper\0')
        self.assertEqual(values['status'], b'okay\0')
        self.assertEqual(values['phase-gpios'], b''.join(phandle + struct.pack('>II', n, 0)
                                                       for n in (81, 82, 4, 5)))
        for key, value in {'max-steps': 8, 'min-step-interval-us': 4000,
                           'max-step-interval-us': 10000, 'max-motion-duration-ms': 200}.items():
            self.assertEqual(values[key], struct.pack('>I', value))

    def test_explicit_feature_selection(self):
        profile = json.loads((KERNEL / 'common/features/profiles/e5-motor-candidate.json').read_text())
        self.assertEqual(profile['features']['stepper-motor']['selection'], 'selected')
        self.assertFalse(profile['features']['stepper-motor']['alpha-required'])
        catalogue = KERNEL / 'common/features' / profile['catalogue']['file']
        self.assertEqual(hashlib.sha256(catalogue.read_bytes()).hexdigest(), profile['catalogue']['sha256'])
        old = json.loads((KERNEL / 'common/features/profiles/e5-rgb-candidate.json').read_text())
        for name, value in old['features'].items():
            self.assertEqual(profile['features'][name], value)
        self.assertNotIn('stepper-motor', old['features'])

    def test_actual_full_producer(self):
        if ARTIFACTS is None:
            self.skipTest('actual DT/config checked by the full producer')
        nodes = PROPS((ARTIFACTS / 'kernel-native-board.dtb').read_bytes())
        gpio = nodes['/pinctrl@10005000']
        self.assertEqual(gpio['#gpio-cells'], struct.pack('>I', 2))
        self.assertIn('gpio-controller', gpio)
        self.assertEqual(nodes['/gpio_leds']['status'], b'disabled\0')
        self.check_values(nodes['/antenna-stepper'], gpio['phandle'])
        config = (ARTIFACTS / 'kernel.config').read_text().splitlines()
        for line in ('CONFIG_GPIO_PHASE_STEPPER=y', 'CONFIG_LEDS_SPI_RGB_CHAIN=y',
                     '# CONFIG_HW_NAT is not set', '# CONFIG_NETFILTER_XT_TARGET_FLOWOFFLOAD is not set'):
            self.assertIn(line, config)
        features = json.loads((ARTIFACTS / 'features.json').read_text())['features']
        self.assertEqual(features['stepper-motor']['state'], 'built-in')
        self.assertTrue(features['stepper-motor']['configuration-requirements-met'])
        self.assertEqual(features['stepper-motor']['required-modules'], [])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifacts', type=Path)
    args, rest = parser.parse_known_args()
    ARTIFACTS = args.artifacts
    unittest.main(argv=[__file__, *rest])
