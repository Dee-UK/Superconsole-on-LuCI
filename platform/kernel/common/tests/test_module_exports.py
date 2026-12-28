#!/usr/bin/env python3
"""Native module export references require real bounded symbols and PREL32 records."""
from pathlib import Path
import runpy
import struct
import unittest

API=runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/module-exports.py'))


def fixture(namespace=False):
    # A real ET_REL/AArch64 section/symbol/relocation envelope, no executable use.
    strs=b'\0module_api\0';export_strings=b'module_api\0space\0'
    symbols=bytes(24)+struct.pack('<IBBHQQ',1,0x12,0,1,0,4)+struct.pack('<IBBHQQ',0,3,0,2,0,0)
    rels=b''.join(struct.pack('<QQq',off,(idx<<32)|261,add) for off,idx,add in
        ([(0,1,0),(4,2,0),(8,2,11)] if namespace else [(0,1,0),(4,2,0)]))
    labels=['','.text','__ksymtab_strings','__ksymtab_gpl','.rela__ksymtab_gpl','.symtab','.strtab','.shstrtab']
    names=b'\0';offsets=[0]
    for n in labels[1:]:offsets.append(len(names));names+=n.encode()+b'\0'
    blobs=[b'',b'\x1f\x20\x03\xd5',export_strings,bytes(12),rels,symbols,strs,names]
    types=[0,1,1,1,4,2,3,3];headers=[];raw=bytearray(64)
    for i,blob in enumerate(blobs):
        raw+=bytes((-len(raw))%8);pos=len(raw);raw+=blob
        headers.append((offsets[i],types[i],2 if i in [1,2,3] else 0,0,pos,len(blob),5 if i==4 else 6 if i==5 else 0,3 if i==4 else 0,8,24 if i in [4,5] else 0))
    raw+=bytes((-len(raw))%8);off=len(raw)
    for h in headers:raw+=struct.pack('<IIQQQQIIQQ',*h)
    raw[:6]=b'\x7fELF\x02\x01';struct.pack_into('<HH',raw,16,1,183);struct.pack_into('<Q',raw,40,off);struct.pack_into('<HHH',raw,58,64,len(headers),7)
    return raw,headers


class ModuleExports(unittest.TestCase):
    def test_null_and_explicit_native_namespace(self):
        for ns in [False,True]:
            result=API['exports'](fixture(ns)[0])['module_api']
            self.assertEqual(result['namespace'],'space' if ns else '')
            self.assertTrue(result['GPL-only']);self.assertEqual(result['native-relocations-checked'],3 if ns else 2)
    def test_unsupported_missing_or_duplicate_relocations_refused(self):
        raw,headers=fixture();rel=headers[4][4]
        for pos,value in [(rel+8,(1<<32)|262),(rel+24,0),(rel+32,(99<<32)|261)]:
            bad=bytearray(raw);struct.pack_into('<Q',bad,pos,value)
            with self.subTest(pos=pos),self.assertRaises(ValueError):API['exports'](bad)
    def test_undefined_outside_or_conflicting_symbol_identity_refused(self):
        raw,headers=fixture();sym=headers[5][4]+24
        for pos,fmt,value in [(sym+6,'H',0),(sym+8,'Q',999),(sym,'I',0)]:
            bad=bytearray(raw);struct.pack_into('<'+fmt,bad,pos,value)
            with self.subTest(pos=pos),self.assertRaises(ValueError):API['exports'](bad)
    def test_nonzero_table_and_bad_name_refused(self):
        raw,headers=fixture()
        for pos in [headers[3][4],headers[2][4]]:
            bad=bytearray(raw);bad[pos]=255
            with self.assertRaises((ValueError,UnicodeDecodeError)):API['exports'](bad)

    def test_unterminated_symbol_refused_and_localised_definition_supported(self):
        raw,headers=fixture();sym=headers[5][4]+24
        bad=bytearray(raw);bad[headers[6][4]+headers[6][5]-1]=ord('X')
        with self.assertRaises(ValueError):API['exports'](bad)
        bad=bytearray(raw);bad[sym+4]=2
        self.assertIn('module_api',API['exports'](bad))

    def test_nonallocated_table_or_string_target_refused(self):
        raw,headers=fixture();table=struct.unpack_from('<Q',raw,40)[0]
        for index in [2,3]:
            bad=bytearray(raw);struct.pack_into('<Q',bad,table+index*64+8,0)
            with self.assertRaises(ValueError):API['exports'](bad)

    def test_prelink_sections_are_not_postlink_export_tables(self):
        raw,headers=fixture()
        bad=raw.replace(b'__ksymtab_gpl',b'prelink_table')
        self.assertEqual(len(bad),len(raw))
        with self.assertRaisesRegex(ValueError,'export table absent'):API['exports'](bad)

if __name__=='__main__':unittest.main()
