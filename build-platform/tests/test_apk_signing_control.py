"""Run the actual signing recipe's mutation against ADB block boundaries."""
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

RECIPE = Path(__file__).resolve().parents[1] / 'recipes/superconsole-apk-sign.sh'
CODE = re.search(r"<<'PYTAMPER'\n(.*?)\nPYTAMPER", RECIPE.read_text(), re.S)[1]
CONTROL = re.search(r"<<'PYCONTROL'\n(.*?)\nPYCONTROL", RECIPE.read_text(), re.S)[1]


class SigningControl(unittest.TestCase):
    def mutate(self, raw, code=CODE):
        with tempfile.TemporaryDirectory(prefix='apk-sign-control-') as td:
            p = Path(td) / 'test.apk'
            p.write_bytes(raw)
            r = subprocess.run([sys.executable, '-I', '-', str(p)], input=code,
                               capture_output=True, text=True)
            return r.returncode, p.read_bytes()

    def test_decoding_control_preserves_all_authenticated_and_payload_bytes(self):
        raw = b'ADB.pckg' + b'content-and-signature' * 50
        compressor = zlib.compressobj(wbits=-15)
        encoded = b'ADBd' + compressor.compress(raw) + compressor.flush()
        for data in (raw, encoded):
            rc, decoded = self.mutate(data, CONTROL)
            self.assertEqual(rc, 0)
            self.assertEqual(decoded, raw)
        for data in (b'unsupported', encoded[:-1]):
            rc, unchanged = self.mutate(data, CONTROL)
            self.assertNotEqual(rc, 0)
            self.assertEqual(unchanged, data)

    def test_only_signed_metadata_changes_for_every_alignment(self):
        for extended in (False, True):
            for length in range(1, 33):
                header = 16 if extended else 4
                size = header + length
                block = (struct.pack('<IIQ', 3 << 30, 0, size) if extended else
                         struct.pack('<I', size)) + b'm' * length
                block += b'\0' * (-len(block) % 8)
                raw = b'ADB.pckg' + block + b'signature-and-file-data'
                rc, changed = self.mutate(raw)
                self.assertEqual(rc, 0)
                expected = bytearray(raw)
                expected[8 + size - 1] ^= 1
                self.assertEqual(changed, bytes(expected))

    def test_invalid_container_never_changes_bytes(self):
        for raw in (b'', b'ADBdcompressed', b'ADB.pckg' + struct.pack('<I', 4),
                    b'ADB.pckg' + struct.pack('<I', 1 << 30 | 8) + b'test',
                    b'ADB.pckg' + struct.pack('<I', 0x1000),
                    b'ADB.pckg' + struct.pack('<I', 3 << 30)):
            rc, changed = self.mutate(raw)
            self.assertNotEqual(rc, 0)
            self.assertEqual(changed, raw)


if __name__ == '__main__':
    unittest.main()
