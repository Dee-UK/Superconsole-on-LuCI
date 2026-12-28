#!/usr/bin/env python3
"""Exact observed framing and payload preservation; reject every header/entry mutation."""
from pathlib import Path
import runpy
import struct
import unittest

COMMON=Path(__file__).resolve().parents[1]
API=runpy.run_path(str(COMMON/'tools/dt-table.py'))
FIX=runpy.run_path(str(COMMON/'reserved-memory/tests/test_admission.py'))


class Table(unittest.TestCase):
    def test_payload_and_canonical_repeat(self):
        dtb=FIX['encode'](FIX['fixture']());table=API['wrap'](dtb)
        self.assertEqual(table,API['wrap'](dtb));self.assertEqual(API['unwrap'](table),dtb)
        self.assertEqual(len(table),len(dtb)+64)

    def test_each_geometry_word_and_trailing_data_refused(self):
        table=API['wrap'](FIX['encode'](FIX['fixture']()))
        for offset in range(0,64,4):
            bad=bytearray(table);bad[offset+3]^=1
            with self.subTest(offset=offset),self.assertRaises(ValueError):API['unwrap'](bytes(bad))
        for bad in [table[:63],table[:-1],table+b'\0',table[:64]+b'bad!'+table[68:]]:
            with self.assertRaises(ValueError):API['unwrap'](bad)

    def test_invalid_or_padded_raw_payload_refused(self):
        raw=FIX['encode'](FIX['fixture']())
        for bad in [raw+b'\0',raw[:-1],b'not an FDT']:
            with self.assertRaises(ValueError):API['wrap'](bad)


if __name__=='__main__':unittest.main()
