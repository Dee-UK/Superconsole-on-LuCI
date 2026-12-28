#!/usr/bin/env python3
"""Successive board framing preserves existing evidence and never overwrites stages."""
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest

BASE=Path(__file__).resolve().parents[1]
API=runpy.run_path(str(BASE/'tools/qualify-y5-storage-board.py'))
FIX=runpy.run_path(str(BASE.parent/'common/reserved-memory/tests/test_admission.py'))
FRAME=runpy.run_path(str(BASE.parent/'common/tools/dt-table.py'))

class StorageFraming(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve();self.a=self.root/'artifacts';self.w=self.root/'work'
        self.a.mkdir();self.w.mkdir();self.raw=FIX['encode'](FIX['fixture']())
        self.old={'kernel-native-board.dtb':self.raw,'kernel-native-board.dtimg':FRAME['wrap'](self.raw)}
        for n,v in self.old.items():(self.a/n).write_bytes(v)
        self.final=self.root/'final.dtb';tree=FIX['fixture']();tree['/']['model']=b'new software stage\0'
        self.final.write_bytes(FIX['encode'](tree))
    def test_existing_final_container_is_preserved_then_replaced_by_distinct_verified_stage(self):
        API['frame_successor'](self.final,self.a,self.w)
        for n,v in self.old.items():self.assertEqual((self.a/n.replace('kernel-native-board','kernel-pre-retention-board')).read_bytes(),v)
        self.assertEqual(FRAME['unwrap']((self.a/'kernel-native-board.dtimg').read_bytes()),self.final.read_bytes())
        self.assertEqual((self.a/'kernel-native-board.dtb').read_bytes(),self.final.read_bytes())
    def test_invalid_next_payload_does_not_modify_existing_artifacts(self):
        self.final.write_bytes(b'invalid FDT')
        with self.assertRaises(subprocess.CalledProcessError):API['frame_successor'](self.final,self.a,self.w)
        self.assertEqual({p.name:p.read_bytes() for p in self.a.iterdir()},self.old)
    def test_existing_successor_stage_is_never_overwritten(self):
        stage=self.w/'kernel-storage-board.dtimg';stage.write_bytes(b'protected')
        with self.assertRaises(subprocess.CalledProcessError):API['frame_successor'](self.final,self.a,self.w)
        self.assertEqual(stage.read_bytes(),b'protected')
        self.assertEqual({p.name:p.read_bytes() for p in self.a.iterdir()},self.old)

if __name__=='__main__':unittest.main()
