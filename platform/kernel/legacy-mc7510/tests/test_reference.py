import hashlib
from pathlib import Path
import runpy
import struct
import unittest

inspect = runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/inspect-reference.py'))['inspect']


def fixture(*, machine=183, symbol='printk', magic='5.4.238 SMP mod_unload aarch64', dirty=False):
    name = 'sc_mc7510_abi'
    labels = ['.shstrtab', '.symtab', '.strtab', '.modinfo', '.gnu.linkonce.this_module']
    names = b'\0'+b''.join(n.encode()+b'\0' for n in labels)
    strings = b'\0'+symbol.encode()+b'\0'
    symbols = bytes(24)+struct.pack('<IBBHQQ', 1, 16, 0, 0, 0, 0)
    info = ('name='+name+'\0vermagic='+magic+'\0depends=\0license=GPL\0').encode()
    envelope = bytearray(640); envelope[24:24+len(name)] = name.encode()
    if dirty: envelope[600] = 1
    payloads = [names, symbols, strings, info, bytes(envelope)]
    header = bytearray(64); header[:7] = b'\x7fELF\x02\x01\x01'
    struct.pack_into('<HHI', header, 16, 1, machine, 1)
    struct.pack_into('<Q', header, 40, 64+sum(map(len, payloads)))
    struct.pack_into('<HHHHHH', header, 52, 64, 0, 0, 64, 6, 1)
    headers = bytes(64); position = 64
    for n, data in enumerate(payloads):
        kind = 2 if n == 1 else (3 if n in (0, 2) else 1)
        headers += struct.pack('<IIQQQQIIQQ', names.index(labels[n].encode()), kind,
                               0, 0, position, len(data), 3 if n == 1 else 0,
                               0, 1, 24 if n == 1 else 0)
        position += len(data)
    return bytes(header)+b''.join(payloads)+headers


def reference(raw):
    return {'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw),
            'name': 'sc_mc7510_abi', 'imports': ['printk'],
            'vermagic': '5.4.238 SMP mod_unload aarch64',
            'module-envelope-bytes': 640, 'module-name-offset': 24,
            'historical-acceptance': {'scope': 'test fixture only'}}


class Reference(unittest.TestCase):
    def test_inspection_never_admits_new_modules(self):
        raw = fixture(); result = inspect(raw, reference(raw))
        self.assertFalse(result['new-module-admission'])
        self.assertFalse(result['kernel-replacement'])
        self.assertFalse(result['hardware-accessed'])
        self.assertEqual(result['symbol-crc-validations'], 0)

    def test_changed_or_truncated_bytes_refused(self):
        raw = fixture()
        for candidate in (raw[:-1], raw+b'changed', bytes(64)):
            with self.assertRaises(ValueError): inspect(candidate, reference(raw))

    def test_independent_elf_identity_and_import_bounds(self):
        for kwargs in ({'machine': 62}, {'symbol': 'unproven_network_import'},
                       {'magic': '5.4.238 SMP modversions aarch64'}, {'dirty': True}):
            raw = fixture(**kwargs)
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                inspect(raw, reference(raw))


if __name__ == '__main__': unittest.main()
