"""Synthetic regressions for multi-boot incident review; no device captures."""
from pathlib import Path
import runpy
import unittest

API = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'tools/compare-boot.py'))


def log(*messages):
    return ('[0.000000] Linux version synthetic\n' + '\n'.join(messages) + '\n').encode()


class BootComparison(unittest.TestCase):
    def compare(self, reference, candidate):
        return API['compare'](reference, candidate)['candidate-boots']

    def test_inherited_timeout_remains_reported(self):
        fault = '[3.0] scpsys: Failed to power on domain eth at power-ack (-110)'
        boot = self.compare(log(fault), log(fault))[0]
        self.assertEqual(boot['new-or-increased'], [])
        self.assertEqual(boot['inherited-incident-count'], 1)
        self.assertEqual(len(boot['incidents']), 1)

    def test_new_root_mount_failure_outside_kernel_prefix(self):
        result = self.compare(log(), log('mount: mounting /dev/block on /newroot failed: Invalid argument',
                                        'Kernel UBI bootstrap failed: root-mount'))[0]
        self.assertEqual(len(result['new-or-increased']), 2)
        self.assertTrue(all(i['kind'] == 'bootstrap' for i in result['incidents']))

    def test_reboots_do_not_hide_repeated_warnings(self):
        fault = '[1.0] WARNING: domain mismatch'
        boots = self.compare(log(fault) * 2, log(fault, fault) * 2)
        self.assertEqual(len(boots), 2)
        self.assertEqual([b['new-or-increased'][0]['extra-count'] for b in boots], [1, 1])

    def test_presentation_changes_are_not_regressions(self):
        ref = log('[1.0] WARNING: CPU: 1 PID: 8 at driver fn+0x8/0x10',
                  '[2.0] initcall optional+0x0/0x10 returned -19 after 12 usecs')
        new = log('[1.1] WARNING: CPU: 3 PID: 99 at driver fn+0xc/0x18',
                  '[2.2] initcall optional+0x0/0x18 returned -19 after 25 usecs')
        self.assertEqual(self.compare(ref, new)[0]['new-or-increased'], [])

    def test_error_register_and_reserve_changes_remain_significant(self):
        ref = log('[1.0] error -19 sta=0x8000 reserved 80')
        for msg in ['error -110 sta=0x8000 reserved 80',
                    'error -19 sta=0x0000 reserved 80',
                    'error -19 sta=0x8000 reserved 8']:
            with self.subTest(msg=msg):
                self.assertEqual(len(self.compare(ref, log('[1.1] ' + msg))[0]['new-or-increased']), 1)

    def test_short_boot_does_not_qualify_later_reference(self):
        ref = log('[26.5] pcie: error -110')
        result = self.compare(ref, log('[8.0] root: error -22'))[0]
        self.assertTrue(result['reference-later-observations-not-qualified'])

    def test_success_names_and_register_reads_are_not_incidents(self):
        result = self.compare(log(), log('[1.0] calling kernel_panic_sysctls_init+0x0/0x10 @ 1',
            '[1.1] initcall blk_timeout_init+0x0/0x10 returned 0 after 1 usecs',
            '[1.2] CLOCK: SPM=16c value=0x8000 error=0'))[0]
        self.assertEqual(result['incidents'], [])

    def test_missing_banner_is_not_clean_acceptance(self):
        with self.assertRaises(ValueError):
            self.compare(log(), b'[2.0] error -110\n')


if __name__ == '__main__':
    unittest.main()
