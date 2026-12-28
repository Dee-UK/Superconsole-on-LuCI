#!/usr/bin/env python3
"""Reference objects lack module envelopes; their imports still need bounded ELF facts."""
from pathlib import Path
import runpy
import struct
import unittest

BASE=Path(__file__).resolve().parents[2]
API=runpy.run_path(str(BASE/'legacy-mc7510/nft/compile-reference.py'))
FIXTURE=runpy.run_path(str(BASE/'common/tests/test_module_exports.py'))['fixture']


class SourceImports(unittest.TestCase):
    def test_defined_and_undefined_strong_weak_are_distinguished(self):
        raw,headers=FIXTURE();self.assertEqual(API['imports'](raw),[])
        symbol=headers[5][4]+24
        for binding in [1,2]:
            bad=bytearray(raw);bad[symbol+4]=(binding<<4)|2;struct.pack_into('<H',bad,symbol+6,0)
            self.assertEqual(API['imports'](bad),['module_api'])

    def test_bad_string_entry_width_and_duplicate_import_refused(self):
        raw,headers=FIXTURE();symbol=headers[5][4]+24
        struct.pack_into('<H',raw,symbol+6,0)
        bad=bytearray(raw);struct.pack_into('<I',bad,symbol,9999)
        with self.assertRaises(ValueError):API['imports'](bad)
        bad=bytearray(raw);table=struct.unpack_from('<Q',bad,40)[0];struct.pack_into('<Q',bad,table+5*64+56,16)
        with self.assertRaises(ValueError):API['imports'](bad)
        bad=bytearray(raw);struct.pack_into('<IBBHQQ',bad,symbol+24,1,0x12,0,0,0,0)
        with self.assertRaises(ValueError):API['imports'](bad)


if __name__=='__main__':unittest.main()
