#!/usr/bin/env python3
"""Common cohort resolver and disabled board fragment regression checks."""
import json
import os
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[6]
COMMON = ROOT / 'platform/kernel/common'
resolve = runpy.run_path(str(COMMON / 'tools/feature-manifest.py'))['resolve']
properties = runpy.run_path(str(COMMON / 'tools/fdt.py'))['properties']


class Contract(unittest.TestCase):
    def test_additive_catalogue_and_real_resolver(self):
        old = json.loads((COMMON / 'features/catalogue-v7.json').read_text())
        new = json.loads((COMMON / 'features/catalogue-v8.json').read_text())
        self.assertEqual(set(new['features']) - set(old['features']), {'stepper-motor'})
        for name, feature in old['features'].items():
            self.assertEqual(new['features'][name], feature)
        cat = {'features': {'stepper-motor': new['features']['stepper-motor']}}
        for soc in ('mt6890', 'mt6990'):
            profile = {'device': 'fixture', 'soc': soc, 'features': {'stepper-motor': {
                'selection': 'selected', 'alpha-required': False}}}
            config = {'CONFIG_GPIOLIB': 'y', 'CONFIG_GPIO_PHASE_STEPPER': 'm'}
            modules = {'kernel_release': 'fixture', 'modules': [{'name': 'gpio-phase-stepper',
                'path': 'drivers/misc/gpio-phase-stepper/gpio-phase-stepper.ko',
                'sha256': 'a' * 64, 'depends': []}]}
            r = resolve(cat, profile, config, modules)['features']['stepper-motor']
            self.assertTrue(r['configuration-requirements-met'])
            self.assertEqual(len(r['required-modules']), 1)
            with self.assertRaisesRegex(ValueError, 'module absent'):
                resolve(cat, profile, config, {'kernel_release': 'fixture', 'modules': []})
            profile['features']['stepper-motor']['selection'] = 'not-selected'
            r = resolve(cat, profile, config, modules)['features']['stepper-motor']
            self.assertFalse(r['configuration-requirements-met'])
            config['CONFIG_GPIO_PHASE_STEPPER'] = 'n'
            r = resolve(cat, profile, config, modules)['features']['stepper-motor']
            self.assertEqual(r['state'], 'not-selected')

    def test_disabled_board_fragment_compiles_with_controller_relative_pins(self):
        fragment = ROOT / 'platform/kernel/mt6890/dts/e5-motor-candidate.dtsi'
        with tempfile.TemporaryDirectory(prefix='stepper-dt-') as td:
            root = Path(td)
            dts = root / 'test.dts'
            dts.write_text('/dts-v1/;\n/ { pinctrl@10005000 { gpio-controller; #gpio-cells = <2>; }; };\n'
                           + '/include/ "' + str(fragment) + '"\n')
            subprocess.run([os.environ.get('SC_DTC', 'dtc'), '-q', '-I', 'dts', '-O', 'dtb', '-o', str(root / 'test.dtb'),
                            str(dts)], check=True)
            nodes = properties((root / 'test.dtb').read_bytes())
            motor = nodes['/antenna-stepper']
            self.assertEqual(motor['status'], b'disabled\0')
            gpio = nodes['/pinctrl@10005000']['phandle']
            expected = b''.join(gpio + struct.pack('>II', line, 0) for line in (81, 82, 4, 5))
            self.assertEqual(motor['phase-gpios'], expected)
            self.assertEqual(struct.unpack('>I', motor['max-steps']), (64,))


if __name__ == '__main__':
    unittest.main()
