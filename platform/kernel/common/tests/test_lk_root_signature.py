import copy
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile
import unittest

TOOL = runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/inspect-lk-root-signature.py'))


def der(tag, value):
    size = len(value)
    length = bytes([size]) if size < 128 else (lambda b: bytes([128 + len(b)]) + b)(size.to_bytes((size.bit_length()+7)//8, 'big'))
    return bytes([tag]) + length + value


def number(value):
    raw = value.to_bytes(max(1, (value.bit_length()+7)//8), 'big')
    return der(2, (b'\0' if raw[0] & 128 else b'') + raw)


class RootSignature(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='sc-lk-root-test-')
        cls.root = Path(cls.temp.name)
        subprocess.run(['openssl', 'genpkey', '-algorithm', 'RSA', '-pkeyopt', 'rsa_keygen_bits:2048',
                        '-out', str(cls.root/'key')], check=True, capture_output=True)
        cls.spki = subprocess.check_output(['openssl', 'pkey', '-in', str(cls.root/'key'), '-pubout', '-outform', 'DER'], stderr=subprocess.DEVNULL)
        fields = TOOL['children'](cls.spki, TOOL['tlv'](cls.spki, 0))
        rsa = cls.spki[fields[1][2]+1:fields[1][3]]
        n, e = [TOOL['integer'](rsa, x) for x in TOOL['children'](rsa, TOOL['tlv'](rsa, 0))]
        exponent = e.to_bytes((e.bit_length()+7)//8, 'big')
        cls.native = n.to_bytes(256, 'big') + struct.pack('<I', 256) + exponent.ljust(256, b'\0') + struct.pack('<I', len(exponent))

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def metadata(self, hashes=b'\0', size=0):
        marker = der(6, TOOL['IMAGE_HASH']) + der(3, b'\0' + hashes)
        tbs = der(48, self.spki + marker + der(6, TOOL['IMAGE_SIZE']) + number(size))
        at = tbs.index(marker) + len(marker) - len(hashes)
        (self.root/'tbs').write_bytes(tbs)
        signature = subprocess.check_output(['openssl', 'dgst', '-sha256', '-sign', str(self.root/'key'),
                                             '-sigopt', 'rsa_padding_mode:pss', '-sigopt', 'rsa_pss_saltlen:32', str(self.root/'tbs')])
        return {'rootfs,pubk': self.native, 'rootfs,predata': tbs[:at], 'rootfs,hashvallist': hashes,
                'rootfs,postdata': tbs[at+len(hashes):], 'rootfs,sigval': signature}

    def test_signed_placeholder_is_not_root_integrity(self):
        result = TOOL['inspect'](self.metadata())
        self.assertTrue(result['signature-valid'])
        self.assertTrue(result['signed-hash-placeholder'])
        for key in ('chunk-hash-shape-consistent', 'root-payload-verified', 'trust-anchor-authenticated', 'firmware-admitted'):
            self.assertFalse(result[key])

    def test_real_hash_shape_is_still_not_payload_or_trust_proof(self):
        result = TOOL['inspect'](self.metadata(b'1'*64, 128*1024*1024+1))
        self.assertTrue(result['chunk-hash-shape-consistent'])
        self.assertFalse(result['root-payload-verified'])
        self.assertFalse(result['trust-anchor-authenticated'])
        self.assertFalse(result['signed-hash-placeholder'])

    def test_bad_shape_is_reported_without_promotion(self):
        result = TOOL['inspect'](self.metadata(b'1'*32, 128*1024*1024+1))
        self.assertFalse(result['chunk-hash-shape-consistent'])

    def test_corrupt_signed_hash_or_signature_refuses(self):
        original = self.metadata()
        for key in ('rootfs,hashvallist', 'rootfs,sigval'):
            with self.subTest(key=key):
                bad = copy.copy(original); bad[key] = bytes([bad[key][0] ^ 1]) + bad[key][1:]
                with self.assertRaises(ValueError): TOOL['inspect'](bad)

    def test_wrong_native_key_and_incomplete_metadata_refuse(self):
        original = self.metadata()
        bad = copy.copy(original); bad['rootfs,pubk'] = b'\0' + bad['rootfs,pubk'][1:]
        with self.assertRaises(ValueError): TOOL['inspect'](bad)
        for name in original:
            with self.subTest(name=name):
                bad = copy.copy(original); del bad[name]
                with self.assertRaises(ValueError): TOOL['inspect'](bad)

    def test_wrong_split_refuses_even_when_concatenation_is_unchanged(self):
        bad = self.metadata(b'1'*32, 12)
        bad['rootfs,predata'] += bad['rootfs,hashvallist'][:1]
        bad['rootfs,hashvallist'] = bad['rootfs,hashvallist'][1:]
        with self.assertRaisesRegex(ValueError, 'split'): TOOL['inspect'](bad)

    def test_bounded_der_rejects_truncation_and_nonminimal_lengths(self):
        for raw in (b'', b'\x30', b'\x30\x80', b'\x30\x81\x01\0', b'\x30\x82\0\x80', b'\x30\x05\0'):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError): TOOL['tlv'](raw, 0)


if __name__ == '__main__': unittest.main()
