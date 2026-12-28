#!/usr/bin/env python3
"""Two complete compiler archives, exact witnesses and deterministic bytes gate release."""
import copy
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest

API=runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/publish-y5-storage.py'))
sha=lambda raw:hashlib.sha256(raw).hexdigest()

class Publication(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.one=self.root/'one';self.two=self.root/'two'
        self.spec={k:'same' for k in ['profile_sha256','recipe_sha256','env','env_sha256','inputs','env_vars','hostname','binds','resources']}
        self.spec['source']={'dirty':False,'commit':'a'*40,'tree':'b'*40}
        self.native={'job':'first','source-entries':100,'source-inventory-sha256':'c'*64,
            'vmlinux-sha256':'d'*64,'vmlinux-bytes':1000,'ELF64-AArch64':True,
            'driver-postimages':{'drivers/mmc/host/mtk-sd.c':'fd75a415d4e805631f1606f1fa00b3d349fa9a5894cbcdafb04c1ec0df95dd87','drivers/pmdomain/mediatek/mtk-genpd-consumer.c':'4f9005a5e2b3d40ed7a61ec57ea9fda044e9cca3a838ac531c9ee66ee95dab48'}}
        files={'native-compile.log':b'first log','kernel-native-board.dtb':b'board',
            'storage-native-domain-selection.json':json.dumps({'native-driver-binding':{'kernel-elf-sha256':'d'*64}}).encode(),
            'module-cohort.json':json.dumps({'module_count':50,'versioned_imports_matching':2267}).encode(),
            'storage-final-board.json':json.dumps({'final-board-sha256':sha(b'board')}).encode()}
        for folder in [self.one,self.two]:
            folder.mkdir()
            for n,v in files.items():(folder/n).write_bytes(v)
        self.first={'id':'first','status':'succeeded','archived':{'verified_by':'independent'},'spec':self.spec,'artifact_sums':{n:sha(v) for n,v in files.items()}}
        self.repeat=copy.deepcopy(self.first);self.repeat['id']='repeat';self.native2=copy.deepcopy(self.native);self.native2['job']='repeat'
    def check(self):return API['compare'](self.first,self.repeat,self.one,self.two,self.native,self.native2)
    def test_matching_independent_archives_and_nondeterministic_log(self):
        self.assertNotIn('native-compile.log',self.check())
        (self.two/'native-compile.log').write_bytes(b'different log')
        self.repeat['artifact_sums']['native-compile.log']=sha(b'different log')
        self.check()
    def test_controller_sidecar_is_verified_but_unknown_extra_files_refused(self):
        sums=''.join(h+'  '+n+'\n' for n,h in sorted(self.first['artifact_sums'].items())).encode()
        p=self.one/'SHA256SUMS';p.write_bytes(sums);self.check()
        p.write_bytes(b'changed')
        with self.assertRaises(ValueError):self.check()
        p.write_bytes(sums);(self.one/'unknown').write_bytes(b'extra')
        with self.assertRaises(ValueError):self.check()

    def test_failed_unarchived_dirty_or_same_job_refused(self):
        for change in [('status','failed'),('archived',{}),('id','first')]:
            old=copy.deepcopy(self.repeat);self.repeat[change[0]]=change[1]
            with self.subTest(change=change),self.assertRaises(ValueError):self.check()
            self.repeat=old
        self.repeat['spec']['source']['dirty']=True
        with self.assertRaises(ValueError):self.check()
    def test_changed_source_elf_postimage_input_and_artifact_refused(self):
        for key in ['source-inventory-sha256','vmlinux-sha256','driver-postimages']:
            old=copy.deepcopy(self.native2);self.native2[key]='changed' if key!='driver-postimages' else {}
            with self.subTest(key=key),self.assertRaises(ValueError):self.check()
            self.native2=old
        self.repeat['spec']['recipe_sha256']='changed'
        with self.assertRaises(ValueError):self.check()
        self.repeat['spec']['recipe_sha256']='same'
        (self.two/'kernel-native-board.dtb').write_bytes(b'mutated')
        with self.assertRaises(ValueError):self.check()

if __name__=='__main__':unittest.main()
