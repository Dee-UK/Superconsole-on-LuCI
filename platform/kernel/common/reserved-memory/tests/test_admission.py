#!/usr/bin/env python3
"""Synthetic FDT cell and pre-assembly memory-contract regressions; no private data."""
import copy
import hashlib
import json
from pathlib import Path
import runpy
import struct
import tempfile
import unittest
BASE=Path(__file__).resolve().parents[1]
Q=runpy.run_path(str(BASE/'qualify.py'))
A=runpy.run_path(str(BASE.parent/'tools/assembly-contract.py'))
manifest=runpy.run_path(str(BASE.parent/'tests/test_assembly_contract.py'))['manifest']
u32=lambda n:struct.pack('>I',n)
u64=lambda n:struct.pack('>Q',n)


def fixture():
    return {'/':{'#address-cells':u32(2),'#size-cells':u32(2)},
        '/reserved-memory':{'#address-cells':u32(2),'#size-cells':u32(2),'ranges':b''},
        '/reserved-memory/share':{'compatible':b'mediatek,reserve-memory-sspm_share\0','no-map':b'','size':u64(0x210000),'alignment':u64(0x10000),'alloc-ranges':u64(0x40000000)+u64(0x60000000),'phandle':u32(7)},
        '/sspm@10400000':{'compatible':b'mediatek,sspm\0'}}


def encode(nodes):
    strings=bytearray();names={};body=bytearray()
    def emit(path):
        name=path.rsplit('/',1)[-1] if path!='/' else ''
        body.extend(u32(1)+name.encode()+b'\0')
        body.extend(b'\0'*(-len(body)%4))
        for k,v in nodes[path].items():
            if k not in names:names[k]=len(strings);strings.extend(k.encode()+b'\0')
            body.extend(u32(3)+u32(len(v))+u32(names[k])+v);body.extend(b'\0'*(-len(body)%4))
        for child in nodes:
            if child!='/' and (child.rsplit('/',1)[0] or '/')==path:emit(child)
        body.extend(u32(2))
    emit('/');body.extend(u32(9));off=56;string_off=off+len(body);size=string_off+len(strings)
    return struct.pack('>10I',0xd00dfeed,size,off,string_off,40,17,16,0,len(strings),len(body))+bytes(16)+body+strings


class Admission(unittest.TestCase):
    def test_prepared_sspm_reuse_requires_receipt_and_actual_postimages(self):
        prep=runpy.run_path(str(BASE/'prepare-sspm.py'))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();tree=root/'linux';receipt=root/'receipt.json'
            path=tree/prep['PREFIX']/'sspm_helper.c';path.parent.mkdir(parents=True)
            raw=b'prepared-test-source';path.write_bytes(raw)
            lock={'files':{'sspm_helper.c':{'before':'0'*64,'after':hashlib.sha256(raw).hexdigest()}}}
            receipt.write_text(json.dumps(prep['receipt_for'](lock)))
            original=receipt.read_bytes()
            prep['verify_prepared'](tree,receipt,lock)
            self.assertEqual(receipt.read_bytes(),original)
            self.assertEqual(path.read_bytes(),raw)
            path.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'prepared source differs'):
                prep['verify_prepared'](tree,receipt,lock)
            path.write_bytes(raw);record=json.loads(original)
            record['mandatory-power-management-retained']=False
            receipt.write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError,'existing receipt differs'):
                prep['verify_prepared'](tree,receipt,lock)
            receipt.write_bytes(original);path.unlink();path.symlink_to(receipt)
            with self.assertRaisesRegex(ValueError,'source symlink'):
                prep['verify_prepared'](tree,receipt,lock)

    def test_exact_two_cell_size_and_high_reg_address(self):
        n=fixture();self.assertEqual(Q['describe'](encode(n))['sspm-share-bytes'],0x210000)
        n['/reserved-memory/high']={'reg':u64(0x100000000)+u64(0x100000)}
        self.assertEqual(Q['describe'](encode(n))['regions']['/reserved-memory/high']['ranges'][0]['base'],0x100000000)

    def test_bad_cells_and_overlap_refused(self):
        for k,v in [('size',u32(0x210000)),('alignment',u32(0x10000)),('alloc-ranges',u32(0x40000000)+u32(0x60000000)),('size',u64(0)),('alignment',u64(3))]:
            n=fixture();n['/reserved-memory/share'][k]=v
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):Q['describe'](encode(n))
        n=fixture();n['/reserved-memory/a']={'reg':u64(0x70000000)+u64(0x200000)};n['/reserved-memory/b']={'reg':u64(0x70100000)+u64(0x100000)}
        with self.assertRaisesRegex(ValueError,'overlapping'):Q['describe'](encode(n))

    def test_firmware_reservation_is_not_shared_memory(self):
        n=fixture();n['/reserved-memory/firmware']={'compatible':b'mediatek,SSPM-reserved\0','reg':u64(0x7feb0000)+u64(0x100000),'phandle':u32(8)}
        n['/sspm@10400000']['memory-region']=u32(8)
        with self.assertRaisesRegex(ValueError,'another region'):Q['describe'](encode(n))
        n['/sspm@10400000']['memory-region']=u32(7);Q['describe'](encode(n))

    def artifact_fixture(self,root):
        raw=encode(fixture());header=struct.pack('>8I',0xd7b7ab1e,len(raw)+64,32,32,1,32,2048,0);entry=struct.pack('>8I',len(raw),64,0,0,0,0,0,0)
        config='\n'.join(k+'=y' for k in ('CONFIG_OF_RESERVED_MEM','CONFIG_MTK_TINYSYS_SSPM_SUPPORT','CONFIG_MTK_TINYSYS_SSPM_V2','CONFIG_MTK_MET_MEM_ALLOC'))+'\n'
        lock=json.loads((BASE/'source.lock.json').read_text())
        source={'version':1,'fix':'sspm-checked-shared-memory-v1','files':lock['files'],'mandatory-power-management-retained':True,'hardware-qualified':False}
        for name,data in [('Image.gz',b'synthetic-test-image'),('kernel-runtime-calibration.dtb',raw),('kernel-runtime-calibration.dtimg',header+entry+raw),('kernel.config',config.encode()),('sspm-source.json',json.dumps(source).encode()),('sspm-regression-tests.txt',b'SSPM actual routines: 57 model scenarios passed; mandatory PM retained; no hardware claim\nSource guards, failed-getter control, probe propagation and undersize mutation: PASS\n')]:
            (root/name).write_bytes(data)

    def test_missing_driver_source_regression_and_undersize_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.artifact_fixture(root);r=Q['qualify'](root);self.assertEqual(r['sspm-layout-bytes'],0x10f000)
            for name in ('sspm-source.json','sspm-regression-tests.txt','kernel.config','kernel-runtime-calibration.dtimg'):
                original=(root/name).read_bytes();(root/name).write_bytes(b'{}')
                with self.subTest(name=name),self.assertRaises((ValueError,KeyError)):Q['qualify'](root)
                (root/name).write_bytes(original)
            # Incorrectly select the 4-MiB MET allocation without growing the DT.
            (root/'kernel.config').write_text((root/'kernel.config').read_text().replace('CONFIG_MTK_MET_MEM_ALLOC=y','CONFIG_MTK_MET_MEM_ALLOC=n'))
            with self.assertRaisesRegex(ValueError,'compiled layout'):Q['qualify'](root)

    def test_assembly_v2_requires_memory_evidence_v1_remains_historical(self):
        m=manifest();A['validate'](m)
        m['assembly']['version']=2
        with self.assertRaises(ValueError):A['validate'](m)
        m['assembly']['boot-memory-artifact']='boot-memory.json'
        with self.assertRaises(ValueError):A['validate'](m)
        m['artifacts']['boot-memory.json']=hashlib.sha256(b'memory').hexdigest();A['validate'](m)
        m['assembly']['version']=1
        with self.assertRaises(ValueError):A['validate'](m)

    def test_raw_native_board_requires_explicit_non_container_scope(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.artifact_fixture(root)
            previous=Q['qualify'](root)
            self.assertNotIn('boot-container-qualified',previous)
            (root/'kernel-native-board.dtb').write_bytes((root/'kernel-runtime-calibration.dtb').read_bytes())
            result=Q['qualify'](root,'kernel-native-board.dtb',None)
            self.assertFalse(result['boot-container-qualified'])
            self.assertNotIn('kernel-runtime-calibration.dtimg',result['artifacts'])
            self.assertIn('kernel-native-board.dtb',result['artifacts'])
            (root/'kernel-runtime-calibration.dtimg').write_bytes(b'invalid-container')
            with self.assertRaisesRegex(ValueError,'truncated'):Q['qualify'](root)
            self.assertTrue(Q['qualify'](root,'kernel-native-board.dtb',None)['software-qualified'])

    def test_named_board_artifacts_are_flat_and_native_dt_mandatory(self):
        for dtb,dtimg in [(None,None),('../board.dtb',None),('/board.dtb',None),('board.dtb','../table.dtimg')]:
            with self.subTest(dtb=dtb,dtimg=dtimg),self.assertRaises(ValueError):
                Q['qualify'](Path('/nonexistent'),dtb,dtimg)


if __name__=='__main__':unittest.main()
