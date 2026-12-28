#!/usr/bin/env python3
"""NAT witness guards, synthetic ELF only; stock inputs stay outside Git."""
import hashlib
import copy
from pathlib import Path
import runpy
import struct
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
API = runpy.run_path(str(BASE/'nft/packet/check-nat-guards.py'))


def fixture(change=None, relocation=None):
    text = bytearray(0xb00); add, setup = 0x100, 0x300
    leaf = bytes(range(40)); text[:40] = leaf
    words = {add+20:0x94000000|((-(add+20)//4)&0x3ffffff),setup+44:0xf9421001}
    words.update({add+i:w for i,w in zip([4,24,28,32,36,40,56,60,64],
        [0x52800021,0xb5000100,0xf9404261,0x721d003f,0x540000a1,0xaa1303e0,0xf9400bf3,0xa8c27bfd,0xd65f03c0])})
    words.update({setup+i:w for i,w in zip([16,56,60,64,0x20c,0x210,0x700,0x71c],
        [0xd5384100,0xf9404280,0x721d001f,0x54000e61,0x52800035,0x17ffff9b,0x2a1503e0,0xd65f03c0])})
    for at,word in words.items():struct.pack_into('<I',text,at,word)
    if change is not None:struct.pack_into('<I',text,*change)
    names=b'\0.text\0.shstrtab\0.rela.text\0';raw=bytearray(64)+text+names
    rel_offset=len(raw)
    if relocation is not None:raw+=struct.pack('<QQq',relocation,283,0)
    shoff=len(raw);raw+=bytes(64)
    raw+=struct.pack('<IIQQQQIIQQ',1,1,6,0,64,len(text),0,0,4,0)
    raw+=struct.pack('<IIQQQQIIQQ',7,3,0,0,64+len(text),len(names),0,0,1,0)
    if relocation is not None:raw+=struct.pack('<IIQQQQIIQQ',17,4,0,0,rel_offset,24,0,1,8,24)
    raw[:6]=b'\x7fELF\x02\x01';struct.pack_into('<HH',raw,16,1,183)
    struct.pack_into('<Q',raw,40,shoff);struct.pack_into('<HHH',raw,58,64,4 if relocation is not None else 3,2)
    exports={n:{'section':'.text','section-offset':o} for n,o in [('nf_ct_nat_ext_add',add),('nf_nat_setup_info',setup)]}
    return bytes(raw),{'leaf-sha256':hashlib.sha256(leaf).hexdigest()},exports


class NatGuards(unittest.TestCase):
    def inspect(self,**kwargs):
        raw,lookup,exports=fixture(**kwargs)
        # Export identity has its independent native-relocation test suite. This
        # fixture isolates the consumer's instruction and executed-range guards.
        with patch.dict(API['EXT']['RELEASE']['CORE']['EXPORTS'],{'exports':lambda _:exports}):
            return API['witnesses'](raw,lookup)

    def test_bounded_native_path_and_layout(self):
        result=self.inspect()
        self.assertEqual(result['extension-ID'],1);self.assertEqual(result['status-byte-offset'],128)
        self.assertEqual(result['thread-canary-byte-offset'],1056)

    def test_changed_branch_id_status_lookup_and_canary_refused(self):
        for change in [(0,0),(0x104,0),(0x114,0x14000000),(0x11c,0xf9404661),
                       (0x338,0xf9404680),(0x33c,0),(0x32c,0xf9440001)]:
            with self.subTest(change=change),self.assertRaises(ValueError):self.inspect(change=change)

    def test_executed_relocations_refused_unreached_allocator_not_entered(self):
        for site in [0,0x114,0x11c,0x310,0x37c,0x50c,0xa00]:
            with self.subTest(site=site),self.assertRaises(ValueError):self.inspect(relocation=site)
        self.inspect(relocation=0x134) # external allocator branch outside selected scope

    def test_complete_exact_logs_only(self):
        log='\n'.join(API['MARKERS'])+'\n';API['validate_log'](log)
        for marker in API['MARKERS']:
            for changed in [log+marker,log.replace(marker,''),log.replace(marker,'prefix '+marker)]:
                with self.subTest(marker=marker),self.assertRaises(ValueError):API['validate_log'](changed)
        for bad in ['FAIL','EXCEPTION','UNEXPECTED']:
            with self.assertRaises(ValueError):API['validate_log'](log+bad)

    def test_native_ID_and_confirmed_bit_require_matching_compiler_semantics(self):
        enums={'nf_ct_ext_id':{'enumerators':{'NF_CT_EXT_NAT':1,'NF_CT_EXT_NUM':5},'unresolved-enumerators':[]},
               'ip_conntrack_status':{'enumerators':{'IPS_CONFIRMED_BIT':3,'IPS_CONFIRMED':8},'unresolved-enumerators':[]}}
        native={'extension-ID':1,'confirmed-bit':3};API['enum_semantics'](enums,native,5)
        for name,field,value in [('nf_ct_ext_id','NF_CT_EXT_NAT',2),('nf_ct_ext_id','NF_CT_EXT_NUM',6),
                                 ('ip_conntrack_status','IPS_CONFIRMED_BIT',4),('ip_conntrack_status','IPS_CONFIRMED',16)]:
            bad=copy.deepcopy(enums);bad[name]['enumerators'][field]=value
            with self.assertRaises(ValueError):API['enum_semantics'](bad,native,5)
        bad=copy.deepcopy(enums);bad['nf_ct_ext_id']['unresolved-enumerators']=['NF_CT_EXT_NAT']
        with self.assertRaises(ValueError):API['enum_semantics'](bad,native,5)


if __name__=='__main__':unittest.main()
