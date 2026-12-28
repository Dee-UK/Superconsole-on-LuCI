#!/usr/bin/env python3
"""Compiled OF match tables, including native PIE relocations, gate DT admission."""
import copy
from pathlib import Path
import runpy
import struct
import unittest

API=runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/check-native-of-match.py'))


def fixture(relative=False):
    base=0xffffffc080000000
    ro=bytearray(416);ro[64:64+14]=b'test,mmc-host\0'
    if not relative:struct.pack_into('<Q',ro,192,base+400)
    symbols=bytes(24)+struct.pack('<IBBHQQ',1,1,0,1,base,400)
    strings=b'\0msdc_of_ids\0'
    rela=struct.pack('<QQq',base+192,1027,(base+400)-(1<<64)) if relative else b''
    names=b'\0.rodata\0.strtab\0.symtab\0.rela.dyn\0.shstrtab\0'
    blobs=[b'',bytes(ro),strings,symbols,rela,names]
    kinds=[0,1,3,2,4,3];name_offsets=[0,1,9,17,25,35]
    result=bytearray(64);headers=[]
    for i,raw in enumerate(blobs):
        result+=bytes((-len(result))%8);offset=len(result);result+=raw
        headers.append((name_offsets[i],kinds[i],2 if i==1 else 0,base if i==1 else 0,
            offset,len(raw),2 if i==3 else 0,0,8,24 if i in [3,4] else 0))
    result+=bytes((-len(result))%8);shoff=len(result)
    for h in headers:result+=struct.pack('<IIQQQQIIQQ',*h)
    result[:6]=b'\x7fELF\x02\x01';struct.pack_into('<HH',result,16,3 if relative else 2,183)
    struct.pack_into('<Q',result,40,shoff);struct.pack_into('<HHH',result,58,64,len(headers),5)
    return result


class NativeMatch(unittest.TestCase):
    def setUp(self):
        self.tree={'/':{},'/mmc':{'compatible':b'test,mmc-host\0'}}

    def verify(self,raw=None):return API['verify'](raw or fixture(),self.tree,'msdc_of_ids',['/mmc'])

    def test_linked_table_and_actual_relative_relocation(self):
        for relative in [False,True]:
            result=self.verify(fixture(relative))
            self.assertTrue(result['compiled-compatible-match-proven'])
            self.assertFalse(result['runtime-binding-proven'])
            self.assertEqual(result['native-relative-relocations-applied'],int(relative))

    def test_fixed_driver_null_data_requires_explicit_v2_mode(self):
        raw=fixture();off=struct.unpack_from('<Q',raw,40)[0]
        ro=struct.unpack_from('<IIQQQQIIQQ',raw,off+64)
        struct.pack_into('<Q',raw,ro[4]+192,0)
        with self.assertRaises(ValueError):self.verify(raw)
        result=API['verify'](raw,self.tree,'msdc_of_ids',['/mmc'],False)
        self.assertEqual(result['version'],2)
        self.assertEqual(result['match-data-policy'],'not-used-by-fixed-driver')
        self.assertTrue(result['compiled-compatible-match-proven'])
        with self.assertRaises(ValueError):API['verify'](raw,self.tree,'msdc_of_ids',['/mmc'],0)

    def test_unmatched_missing_and_disabled_nodes_refused(self):
        for row in [{},{'compatible':b'test,other\0'},
                    {'compatible':b'test,mmc-host'},
                    {'compatible':b'test,mmc-host\0','status':b'disabled\0'}]:
            self.tree['/mmc']=row
            with self.subTest(row=row),self.assertRaises(ValueError):self.verify()
        self.tree['/mmc']={'compatible':b'test,mmc-host\0'};self.tree['/']['status']=b'disabled\0'
        with self.assertRaises(ValueError):self.verify()

    def test_module_changed_architecture_and_truncated_elf_refused(self):
        for offset,value in [(16,1),(18,62)]:
            raw=fixture();struct.pack_into('<H',raw,offset,value)
            with self.assertRaises(ValueError):self.verify(raw)
        with self.assertRaises(ValueError):self.verify(fixture()[:-8])

    def test_unsupported_duplicate_or_misplaced_relative_relocation_refused(self):
        raw=fixture(True);off=struct.unpack_from('<Q',raw,40)[0]
        h=struct.unpack_from('<IIQQQQIIQQ',raw,off+4*64)
        for pos,value in [(h[4]+8,1025),(h[4],0xffffffc080000080)]:
            changed=bytearray(raw);struct.pack_into('<Q',changed,pos,value)
            with self.assertRaises(ValueError):self.verify(changed)
        # Raw nonzero data plus a RELATIVE relocation would be ambiguous.
        changed=bytearray(raw);ro=struct.unpack_from('<IIQQQQIIQQ',raw,off+64)
        struct.pack_into('<Q',changed,ro[4]+192,0xffffffc080000190)
        with self.assertRaises(ValueError):self.verify(changed)

    def test_bad_data_pointer_terminator_and_name_type_match_refused(self):
        raw=fixture();off=struct.unpack_from('<Q',raw,40)[0];ro=struct.unpack_from('<IIQQQQIIQQ',raw,off+64)
        for pos,value in [(ro[4]+192,0),(ro[4]+192,1)]:
            changed=bytearray(raw);struct.pack_into('<Q',changed,pos,value)
            with self.assertRaises(ValueError):self.verify(changed)
        for pos in [ro[4],ro[4]+200]:
            changed=bytearray(raw);changed[pos]=1
            with self.assertRaises(ValueError):self.verify(changed)


if __name__=='__main__':unittest.main()
