#!/usr/bin/env python3
"""A new corrective cohort must preserve source, actual regressions and unit contracts."""
import copy
import json
from pathlib import Path
import runpy
import unittest

BASE=Path(__file__).resolve().parents[1];COMMON=BASE.parent/'common'
API=runpy.run_path(str(BASE/'tools/publish-cellular.py'))


class CellularPublication(unittest.TestCase):
    def test_profile_is_independent_and_retains_identity_calibration_and_firmware(self):
        profile=API['profile_for']({'spec':{'source':{'commit':'a'*40}}})
        frozen=json.loads((COMMON/'features/profiles/e5-platform-alpha-2.json').read_text())
        for name in ['hardware-identity','wireless-calibration','wireless-firmware']:
            self.assertEqual(profile['board-contracts'][name],frozen['board-contracts'][name])
        freeze=profile['board-contracts']['alpha-freeze']
        self.assertEqual(freeze['cohort-id'],'e5-6.12.112-sc-cellular.1')
        self.assertEqual(freeze['baseline-source'],'a'*40)
        self.assertEqual(set(profile['features']),set(json.loads((COMMON/'features/catalogue-v3.json').read_text())['features']))
        self.assertEqual(profile['features']['power-domain-retention']['selection'],'not-selected')

    def test_rx_source_and_actual_native_host_regression_cannot_drift(self):
        lock=json.loads((COMMON/'net/cellular/software-fallback-source.lock.json').read_text())
        source={k:lock[k] for k in ['source-before-sha256','source-after-sha256','function-before-sha256','function-after-sha256']}
        source.update({'legacy-HNAT-owner-added':False,'DMA-or-descriptor-layout-changed':False,
            'absent-legacy-hook':'software-queue-delivery','present-hook-zero':'existing-owner-consumes',
            'present-hook-nonzero':'software-queue-delivery','native-no-HNAT-branch':'unchanged'})
        tests=json.loads((BASE.parents[2]/'qualification/kernel/evidence/common-cellular-software-rx-20261129.json').read_text());tests['sanitizers']=False
        API['check_rx'](source,tests)
        for name,value in [('legacy-HNAT-owner-added',True),('DMA-or-descriptor-layout-changed',True),
                           ('source-after-sha256','b'*64),('present-hook-zero','software-queue-delivery')]:
            changed=copy.deepcopy(source);changed[name]=value
            with self.subTest(name=name),self.assertRaises(ValueError):API['check_rx'](changed,tests)
        for name,value in [('actual-routine-cases',1),('unsafe-mutations-rejected',0),('sanitizers',True)]:
            changed=copy.deepcopy(tests);changed[name]=value
            with self.subTest(name=name),self.assertRaises(ValueError):API['check_rx'](source,changed)


if __name__=='__main__':unittest.main()
