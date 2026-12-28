#!/usr/bin/env python3
"""GPL classifications require positive native search and relocation witnesses."""
import copy
from pathlib import Path
import runpy
import struct
import unittest

API = runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/inspect-export-license.py'))


def fixture():
    raw = bytearray(2048)
    # ADRP x19, pc-page; ADD x19,x19,#256; row array starts at512.
    struct.pack_into('<II', raw, 64, 0x90000013, 0x91040273)
    base = 0xffffffc010080000
    proof = {'version': 1, 'search-record-bytes': 32, 'array-offset': 512,
             'array-base-instructions-offset': 64, 'first-array-record-addend': 256,
             'relative-relocations-offset': 1024, 'linked-virtual-base': hex(base),
             'instruction-witnesses': {'0x40': ['0x90000013', '0x91040273']}}
    layout = {'tables': [{'id': 'plain', 'offset': 1504, 'entries': 4},
                         {'id': 'gpl', 'offset': 1552, 'entries': 3}]}
    end = 1588
    for row, values in enumerate([[1504, 1552, end], [1552, end, end], [end]*3]):
        struct.pack_into('<I', raw, 512+row*32+24, row)
        for field, value in enumerate(values):
            struct.pack_into('<QQQ', raw, 1024+(row*3+field)*24,
                             base+512+row*32+field*8, 1027, base+value)
    return raw, layout, proof


class ExportLicense(unittest.TestCase):
    def test_actual_search_record_classes(self):
        raw, layout, proof = fixture()
        result = API['classify'](raw, layout, proof)
        self.assertEqual(set(result), {'plain', 'gpl'})
        self.assertFalse(result['plain']['GPL-only'])
        self.assertTrue(result['gpl']['GPL-only'])
        self.assertEqual(result['gpl']['native-license-enum'], 1)

    def test_adrp_signed_pages_register_flow_and_opcode(self):
        self.assertEqual(API['adrp_add'](0x90000013, 0x91040273, 64), 256)
        # ADRP x19,-1 page, at pc0x3000; ADD #256.
        self.assertEqual(API['adrp_add'](0xf0fffff3, 0x91040273, 0x3000), 0x2100)
        for first, second in [(0x10000013, 0x91040273), (0x90000013, 0x11040273),
                              (0x90000013, 0x91440273), (0x90000012, 0x91040273),
                              (0x90000013, 0x91040272), (0x90000013, 0x91040253)]:
            with self.subTest(first=first, second=second), self.assertRaises(ValueError):
                API['adrp_add'](first, second, 64)

    def test_instruction_and_array_preimages_required(self):
        raw, layout, proof = fixture()
        changed = bytearray(raw); changed[64] ^= 1
        with self.assertRaises(ValueError): API['classify'](changed, layout, proof)
        for key, value in [('array-offset', 520), ('first-array-record-addend', 0),
                           ('array-base-instructions-offset', -1), ('search-record-bytes', 40)]:
            bad = {**proof, key: value}
            with self.subTest(key=key), self.assertRaises(ValueError): API['classify'](raw, layout, bad)

    def test_all_relocation_records_required_with_exact_target_kind_and_addend(self):
        raw, layout, proof = fixture()
        for index in range(9):
            for field in range(3):
                changed = bytearray(raw); changed[1024+index*24+field*8] ^= 8
                with self.subTest(index=index, field=field), self.assertRaises(ValueError):
                    API['classify'](changed, layout, proof)
        for value in [-1, 1025, len(raw)-8]:
            with self.assertRaises(ValueError):
                API['classify'](raw, layout, {**proof, 'relative-relocations-offset': value})

    def test_license_unused_padding_and_raw_pointer_slots_fail_closed(self):
        raw, layout, proof = fixture()
        for row in range(3):
            for field in [0, 8, 16, 24, 28, 29, 30, 31]:
                changed = bytearray(raw); changed[512+row*32+field] ^= 1
                with self.subTest(row=row, field=field), self.assertRaises(ValueError):
                    API['classify'](changed, layout, proof)

    def test_changed_table_bounds_and_image_are_not_license_evidence(self):
        raw, layout, proof = fixture()
        changed = copy.deepcopy(layout); changed['tables'][0]['entries'] = 5
        with self.assertRaises(ValueError): API['classify'](raw, changed, proof)
        for short in [raw[:96], raw[:600], raw[:1040]]:
            with self.assertRaises(ValueError): API['classify'](short, layout, proof)
        with self.assertRaises(ValueError): API['inspect'](raw)


if __name__ == '__main__': unittest.main()
