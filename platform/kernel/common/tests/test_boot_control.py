#!/usr/bin/env python3
"""Actual common record planner plus unsafe-source controls, no device backend."""
from pathlib import Path
import runpy
import unittest

API = runpy.run_path(str(Path(__file__).resolve().parents[1]/'boot-control/check.py'))
TRANSACTION = runpy.run_path(str(Path(__file__).resolve().parents[1]/'boot-control/check-transaction.py'))
CONTROL = runpy.run_path(str(Path(__file__).resolve().parents[1]/'boot-control/check-control.py'))


class BootControl(unittest.TestCase):
    def test_record_contract_and_erase_prefix_invariant(self):
        result = API['check']()
        self.assertEqual(result['actual-planner-cases'], 9416)
        self.assertEqual(result['unsafe-controls-rejected'], 6)
        self.assertFalse(result['native-write-transport-implemented'])
        self.assertFalse(result['hardware-accessed'])

    def test_transaction_errors_revalidation_and_cleanup(self):
        result = TRANSACTION['check']()
        self.assertEqual(result['actual-transaction-cases-per-error-sign'], 10390)
        self.assertEqual(result['unsafe-controls-rejected'], 11)
        self.assertFalse(result['native-write-transport-implemented'])
        self.assertFalse(result['hardware-accessed'])

    def test_narrow_native_request_and_read_only_status(self):
        result = CONTROL['check']()
        self.assertEqual(result['request-query-cases-per-error-sign'], 1068)
        self.assertEqual(result['unsafe-controls-rejected'], 6)
        self.assertTrue(result['invalid-requests-touch-no-backend'])
        self.assertTrue(result['query-calls-no-write-scope-or-media-writer'])
        self.assertFalse(result['native-NAND-transport-implemented'])
        self.assertFalse(result['native-NVMEM-API-compiled'])
        self.assertFalse(result['profile-or-Kbuild-activated'])


if __name__ == '__main__': unittest.main()
