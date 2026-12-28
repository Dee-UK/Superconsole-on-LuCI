#!/usr/bin/env python3
"""Independent ELF load-map/text preservation and exact execution-log guards."""
from pathlib import Path
import runpy
import struct
import unittest

BASE = Path(__file__).resolve().parents[1]/'nft/packet'
COMPILE = runpy.run_path(str(BASE/'compile.py'))
EXECUTE = runpy.run_path(str(BASE/'execute.py'))


def elf(kind, parts):
    names = b'\0.shstrtab\0'+b''.join(name.encode()+b'\0' for name, _, _ in parts)
    count = len(parts) if kind == 2 else 0
    body = bytearray(64+count*56)
    offsets = []
    for _, _, data in parts:
        offsets.append(len(body)); body.extend(data)
    strings_offset = len(body); body.extend(names)
    sections_offset = len(body)
    body[:7] = b'\x7fELF\x02\x01\x01'
    struct.pack_into('<HHI', body, 16, kind, 183, 1)
    struct.pack_into('<QQQ', body, 24, 0x40080000 if kind == 2 else 0, 64 if count else 0, sections_offset)
    struct.pack_into('<HHHHHH', body, 52, 64, 56 if count else 0, count, 64, len(parts)+2, len(parts)+1)
    for i, ((_, addr, data), offset) in enumerate(zip(parts, offsets)):
        if count: struct.pack_into('<IIQQQQQQ', body, 64+i*56, 1, 5, offset, addr, addr, len(data), len(data), 1)
    body.extend(bytes(64))
    for (name, addr, data), offset in zip(parts, offsets):
        body.extend(struct.pack('<IIQQQQIIQQ', names.index(name.encode()+b'\0'), 1, 6 if count else 0,
                                addr, offset, len(data), 0, 0, 1, 0))
    body.extend(struct.pack('<IIQQQQIIQQ', 1, 3, 0, 0, strings_offset, len(names), 0, 0, 1, 0))
    return bytes(body)


class SharedFields(unittest.TestCase):
    def setUp(self):
        self.image = b'exact retained instruction bytes'
        self.modules = {'xt_mark.ko': elf(1, [('.text', 0, b'mark')]),
                        'xt_CLASSIFY.ko': elf(1, [('.text', 0, b'classify')])}
        self.fixture = elf(2, [('.text', 0x40080000, b'code'), ('.xt_mark', 0x40200000, b'mark'),
                               ('.xt_CLASSIFY', 0x40201000, b'classify'), ('.retained', 0x41000000, self.image)])

    def test_exact_payloads_and_load_mapping(self):
        COMPILE['verify_payloads'](self.fixture, self.image, self.modules)
        for old, new in [(b'mark', b'bark'), (b'classify', b'Classify'), (b'exact retained', b'Exact retained')]:
            with self.assertRaises(ValueError):
                COMPILE['verify_payloads'](self.fixture.replace(old, new, 1), self.image, self.modules)

    def test_invalid_loader_maps_refused(self):
        for offset, fmt, value in [(24, '<Q', 0x41000000), (64+24, '<Q', 0x40080004),
                                    (64+32, '<Q', 0x40080004), (64+4, '<I', 7),
                                    (64+40, '<Q', 1), (58, '<H', 63)]:
            raw = bytearray(self.fixture); struct.pack_into(fmt, raw, offset, value)
            with self.subTest(offset=offset), self.assertRaises(ValueError): COMPILE['fixture_sections'](bytes(raw))

    def test_truncated_wrong_arch_and_object_not_executable(self):
        for raw in [self.fixture[:63], self.fixture[:-1], self.modules['xt_mark.ko'],
                    self.fixture[:18]+b'\x3e\0'+self.fixture[20:]]:
            with self.assertRaises(ValueError): COMPILE['fixture_sections'](raw)

    def test_execution_markers_never_hide_faults(self):
        log = '\n'.join(EXECUTE['MARKERS'])+'\n'; EXECUTE['validate_log'](log)
        for marker in EXECUTE['MARKERS']:
            for changed in [log.replace(marker, ''), log+marker+'\n']:
                with self.assertRaises(ValueError): EXECUTE['validate_log'](changed)
        for fault in ['FAIL', 'EXCEPTION', 'UNEXPECTED']:
            with self.assertRaises(ValueError): EXECUTE['validate_log'](log+fault)


if __name__ == '__main__': unittest.main()
