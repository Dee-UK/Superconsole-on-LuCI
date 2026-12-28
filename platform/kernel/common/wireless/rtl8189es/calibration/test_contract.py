from pathlib import Path
import runpy
import unittest

FIXTURE = runpy.run_path(str(Path(__file__).with_name('test_profile.py')))
API = FIXTURE['factory']


class FactoryContract(unittest.TestCase):
    def test_redundant_evidence_is_required_and_wire_format_is_preserved(self):
        cal, rf = FIXTURE['record']()
        raw = API.encode_verified(cal, cal, FIXTURE['fixture_mac'](), rf)
        self.assertEqual(raw, API.encode(cal, FIXTURE['fixture_mac'](), rf))
        self.assertEqual(len(raw), 128)
        self.assertEqual(raw[:16], b'ER701CAL\x01' + bytes(7))
        self.assertEqual(raw[16:22], bytes((2, 17, 34, 51, 68, 85)))
        self.assertEqual(raw[22:24], bytes((22, 31)))
        with self.assertRaisesRegex(ValueError, 'redundant'):
            API.encode_verified(cal, cal + b'\n', FIXTURE['fixture_mac'](), rf)

    def test_duplicate_rf_evidence_is_refused_even_when_last_value_matches(self):
        cal, rf = FIXTURE['record']()
        for value in ('00' * 14, '2b' * 14):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'duplicate'):
                API.encode(cal, FIXTURE['fixture_mac'](),
                           (API.FIELDS[0] + ': ' + value + '\n').encode() + rf)

    def test_missing_or_inconsistent_live_rf_evidence_is_refused(self):
        cal, rf = FIXTURE['record']()
        for candidate in (b'', rf.replace(b'ther: 22', b'ther: 23'),
                          rf.replace(b'xcap: 31', b'xcap: 0')):
            with self.assertRaisesRegex(ValueError, 'differs'):
                API.encode(cal, FIXTURE['fixture_mac'](), candidate)


if __name__ == '__main__':
    unittest.main()
