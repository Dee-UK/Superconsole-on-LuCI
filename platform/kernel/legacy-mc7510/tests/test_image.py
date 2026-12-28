import gzip
import hashlib
from pathlib import Path
import runpy
import unittest

API = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'tools/inspect-image.py'))
CONFIG = b'CONFIG_ARM64=y\nCONFIG_IKCONFIG=y\nCONFIG_MODULES=y\n# CONFIG_MODVERSIONS is not set\n'


def image(config=CONFIG, payload=None):
    header = bytearray(64)
    header[56:60] = b'ARMd'
    return bytes(header) + b'Linux version 5.4.238 (fixture)\0IKCFG_ST' + (
        gzip.compress(config, mtime=0) if payload is None else payload) + b'IKCFG_ED'


def reference(raw):
    return {'retained-image-sha256': hashlib.sha256(raw).hexdigest(),
            'retained-image-bytes': len(raw), 'version': '5.4.238',
            'matching-zte-generated-headers-available': False}


class ImageInspection(unittest.TestCase):
    def test_observed_configuration_does_not_admit_modules_or_signatures(self):
        raw = image()
        result = API['inspect'](raw, reference(raw))
        self.assertEqual(result['config']['CONFIG_MODULES'], 'y')
        self.assertEqual(result['config']['CONFIG_MODVERSIONS'], 'n')
        self.assertEqual(result['config']['CONFIG_MODULE_SIG_FORCE'], 'absent')
        for name in ('new-module-admission', 'kernel-replacement', 'hardware-accessed',
                     'boot-signature-verification', 'firmware-assembly-admitted'):
            self.assertFalse(result[name])

    def test_changed_identity_header_and_version_are_rejected(self):
        original = image()
        with self.assertRaisesRegex(ValueError, 'exact retained'):
            API['inspect'](original[:-1], reference(original))
        for raw in (b'bad!' + original[4:56] + b'bad!' + original[60:],
                    original.replace(b'5.4.238', b'5.4.239')):
            with self.assertRaises(ValueError):
                API['inspect'](raw, reference(raw))

    def test_ambiguous_or_incomplete_evidence_is_rejected(self):
        for raw in (image() + b'IKCFG_ST', image() + b'IKCFG_ED',
                    image(payload=b'bad gzip'), image(payload=gzip.compress(CONFIG)[:-4]),
                    image(payload=gzip.compress(CONFIG) + gzip.compress(CONFIG)),
                    image(CONFIG + b'CONFIG_MODULES=m\n'),
                    image(CONFIG + b'# CONFIG_MODULES is not set\n'),
                    image(CONFIG + b'CONFIG_BROKEN\n'), image(CONFIG + b'\xff\n'),
                    image(CONFIG + b'\0\n'), image(CONFIG.rstrip(b'\n'))):
            with self.subTest(size=len(raw)), self.assertRaises(ValueError):
                API['inspect'](raw, reference(raw))

    def test_decompression_limit_is_enforced(self):
        raw = image(CONFIG + b'#' * API['CONFIG_LIMIT'] + b'\n')
        with self.assertRaisesRegex(ValueError, 'exceeds bound'):
            API['inspect'](raw, reference(raw))

    def test_native_mixed_case_kconfig_symbols_are_retained(self):
        _, config = API['config_from_image'](image(
            CONFIG + b'CONFIG_I2C_MUX_PCA954x=y\n# CONFIG_SCSI_DC395x is not set\n'))
        self.assertEqual(config['CONFIG_I2C_MUX_PCA954x'], 'y')
        self.assertEqual(config['CONFIG_SCSI_DC395x'], 'n')


if __name__ == '__main__':
    unittest.main()
