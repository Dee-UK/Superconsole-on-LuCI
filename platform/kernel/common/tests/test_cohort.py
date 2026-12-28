#!/usr/bin/env python3
import importlib.util
import hashlib
import json
import copy
from pathlib import Path
import struct
import tempfile
import unittest
spec=importlib.util.spec_from_file_location('cohort',Path(__file__).resolve().parents[1]/'tools/verify-cohort.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


def elf(crc=17,depends='',name='test'):
    # Minimal independent ELF64 ET_REL fixture with a conventional 64-byte modversion.
    names=b'\0.shstrtab\0__versions\0.modinfo\0'
    version=struct.pack('<Q',crc)+b'module_layout\0'.ljust(56,b'\0')
    info=('name='+name+'\0vermagic=6.12.112 SMP modversions aarch64\0depends='+depends+'\0').encode()
    header=bytearray(64);header[:7]=b'\x7fELF\x02\x01\x01';struct.pack_into('<HHI',header,16,1,183,1)
    payload=names+version+info;offset=64+len(payload)
    struct.pack_into('<Q',header,40,offset);struct.pack_into('<HHHH',header,52,64,0,0,64);struct.pack_into('<HH',header,60,4,1)
    headers=bytes(64)
    for n,start,size,kind in [(1,64,len(names),3),(11,64+len(names),len(version),1),(22,64+len(names)+len(version),len(info),1)]:
        headers+=struct.pack('<IIQQQQIIQQ',n,kind,0,0,start,size,0,0,1,0)
    return bytes(header)+payload+headers


class Cohort(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.modules=self.root/'modules';self.modules.mkdir();(self.modules/'test.ko').write_bytes(elf())
        self.sym=self.root/'Module.symvers';self.sym.write_text('0x11\tmodule_layout\tvmlinux\tEXPORT_SYMBOL\n')
    def check(self):return m.verify(self.sym,self.modules,'6.12.112')
    def test_valid(self):self.assertEqual(self.check()['versioned_imports_matching'],1)
    def test_crc(self):
        (self.modules/'test.ko').write_bytes(elf(crc=18))
        with self.assertRaises(ValueError):self.check()
    def test_missing_export(self):
        self.sym.write_text('0x11\tother\tvmlinux\tEXPORT_SYMBOL\n')
        with self.assertRaises(ValueError):self.check()
    def test_duplicate_export(self):
        self.sym.write_text(self.sym.read_text()*2)
        with self.assertRaises(ValueError):self.check()
    def test_missing_provider(self):
        self.sym.write_text('0x11\tmodule_layout\tdrivers/missing\tEXPORT_SYMBOL\n')
        with self.assertRaises(ValueError):self.check()
    def test_missing_dependency(self):
        (self.modules/'test.ko').write_bytes(elf(depends='missing'))
        with self.assertRaises(ValueError):self.check()
    def test_duplicate_module(self):
        (self.modules/'other.ko').write_bytes(elf())
        with self.assertRaises(ValueError):self.check()
    def test_truncated_sections(self):
        (self.modules/'test.ko').write_bytes(elf()[:-1])
        with self.assertRaises(ValueError):self.check()
    def test_wrong_arch(self):
        b=bytearray(elf());struct.pack_into('<H',b,18,62);(self.modules/'test.ko').write_bytes(b)
        with self.assertRaises(ValueError):self.check()
    def test_release(self):
        with self.assertRaises(ValueError):m.verify(self.sym,self.modules,'6.12.113')
    def test_empty(self):
        (self.modules/'test.ko').unlink()
        with self.assertRaises(ValueError):self.check()


def unversioned_elf(*,symbol='module_layout',weak='optional',depends='',magic='6.18.44-test SMP aarch64',entsize=24,link=3):
    parts=[('.shstrtab',3,b'',0,0),('.symtab',2,b'',link,entsize),('.strtab',3,b'',0,0),('.modinfo',1,b'',0,0)]
    names=b'\0'+b''.join(n.encode()+b'\0' for n,_,_,_,_ in parts)
    strings=b'\0'+symbol.encode()+b'\0'+weak.encode()+b'\0'
    symbols=bytes(24)+struct.pack('<IBBHQQ',1,16,0,0,0,0)+struct.pack('<IBBHQQ',len(symbol)+2,32,0,0,0,0)
    info=('name=test\0vermagic='+magic+'\0depends='+depends+'\0').encode()
    data=[names,symbols,strings,info];header=bytearray(64);header[:7]=b'\x7fELF\x02\x01\x01';struct.pack_into('<HHI',header,16,1,183,1)
    payload=b''.join(data);struct.pack_into('<Q',header,40,64+len(payload));struct.pack_into('<HHHH',header,52,64,0,0,64);struct.pack_into('<HH',header,60,5,1)
    headers=bytes(64);pos=64
    for (name,kind,_,ref,size),content in zip(parts,data):
        headers+=struct.pack('<IIQQQQIIQQ',names.index(name.encode()+b'\0'),kind,0,0,pos,len(content),ref,0,1,size);pos+=len(content)
    return bytes(header)+payload+headers


class ExactUnversioned(unittest.TestCase):
    setUp=Cohort.setUp
    def setup_unversioned(self,**kwargs):
        self.config=self.root/'kernel.config';self.config.write_text('# CONFIG_MODVERSIONS is not set\n')
        self.image=self.root/'Image.abi-only';self.image.write_bytes(b'exact compiled image')
        self.origin=self.root/'module-origin.json'
        (self.modules/'test.ko').write_bytes(unversioned_elf(**kwargs));self.rebind_origin()
    def rebind_origin(self):
        sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
        self.record={'schema':1,'build-id':'fixture-compiled','source-commit':'1'*40,'archive-manifest-sha256':'a'*64,'kernel-config-sha256':sha(self.config),'symvers-sha256':sha(self.sym),'kernel-image-sha256':sha(self.image),'modules':{p.relative_to(self.modules).as_posix():sha(p) for p in self.modules.rglob('*.ko')}}
        self.save_origin()
    def save_origin(self):self.origin.write_text(json.dumps(self.record))
    def check_exact(self):return m.verify(self.sym,self.modules,'6.18.44-test',config=self.config,origin=self.origin,kernel_image=self.image)
    def test_explicit_origin_with_no_crc_claim(self):
        self.setup_unversioned();r=self.check_exact();self.assertEqual(r['module-verification-version'],2);self.assertEqual(r['versioned_imports_matching'],0);self.assertEqual(r['unversioned_imports_resolved'],1);self.assertEqual(r['modules'][0]['unresolved_weak_imports'],['optional'])
        with self.assertRaises(ValueError):m.verify(self.sym,self.modules,'6.18.44-test')
        with self.assertRaisesRegex(ValueError,'requires exact build origin'):m.verify(self.sym,self.modules,'6.18.44-test',config=self.config)
    def test_import_facts_do_not_change_module_version_admission(self):
        strong,weak,info=m.symbol_imports(unversioned_elf())
        self.assertEqual(strong,{'module_layout'});self.assertEqual(weak,{'optional'})
        self.assertEqual(info['name'],['test'])
        with self.assertRaisesRegex(ValueError,'versioned module in unversioned cohort'):
            m.unversioned_module(elf())
    def test_changed_input_refused(self):
        for name in ['kernel.config','Image.abi-only','Module.symvers','modules/test.ko']:
            self.setup_unversioned();p=self.root/name;p.write_bytes(p.read_bytes()+b'changed')
            with self.assertRaises(ValueError):self.check_exact()
    def test_complete_inventory_required(self):
        for kind in ['missing','extra','changed']:
            self.setup_unversioned()
            if kind=='missing':self.record['modules']={}
            elif kind=='extra':self.record['modules']['other.ko']='b'*64
            else:self.record['modules']['test.ko']='b'*64
            self.save_origin()
            with self.assertRaisesRegex(ValueError,'inventory differs'):self.check_exact()
    def test_unknown_or_conflicting_config_refused(self):
        for text in ['','# CONFIG_MODVERSIONS is not set\nCONFIG_MODVERSIONS=y\n']:
            self.setup_unversioned();self.config.write_text(text);self.rebind_origin()
            with self.assertRaisesRegex(ValueError,'unambiguous'):self.check_exact()
    def test_versioned_config_cannot_use_origin_bypass(self):
        self.setup_unversioned();self.config.write_text('CONFIG_MODVERSIONS=y\n');self.rebind_origin()
        with self.assertRaisesRegex(ValueError,'versioned config'):self.check_exact()
    def test_strong_exports_and_dependencies_required(self):
        for kwargs in [{'symbol':'missing'},{'depends':'missing'}]:
            self.setup_unversioned(**kwargs)
            with self.assertRaises(ValueError):self.check_exact()
    def test_symbol_table_structure_required(self):
        for kwargs in [{'entsize':8},{'link':99},{'link':4}]:
            self.setup_unversioned(**kwargs)
            with self.assertRaisesRegex(ValueError,'symbol table'):self.check_exact()
    def test_vermagic_mode_not_interchangeable(self):
        self.setup_unversioned(magic='6.18.44-test SMP modversions aarch64')
        with self.assertRaisesRegex(ValueError,'version mode'):self.check_exact()
    def test_origin_identities_validated(self):
        for key,value in [('source-commit','invalid'),('archive-manifest-sha256','invalid'),('build-id','../job'),('schema',True)]:
            self.setup_unversioned();self.record[key]=value;self.save_origin()
            with self.assertRaises(ValueError):self.check_exact()

if __name__=='__main__':unittest.main()
