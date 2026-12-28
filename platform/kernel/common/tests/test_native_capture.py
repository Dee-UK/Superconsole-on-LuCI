#!/usr/bin/env python3
"""Native debug evidence cannot accept a changed ELF, inventory or archive member."""
import hashlib
import io
import json
from pathlib import Path
import runpy
import struct
import tarfile
import tempfile
import unittest

API=runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/capture-native-kernel.py'))


class NativeCapture(unittest.TestCase):
    def test_exact_and_corrupt_native_evidence(self):
        elf=bytearray(64);elf[:7]=b'\x7fELF\x02\x01\x01';struct.pack_into('<HHI',elf,16,2,183,1)
        entries={'owned.c':{'type':'file','mode':420,'sha256':'a'*64}};seal=API['COMPOSE']['identity'](entries)
        state={'version':1,'job':'kernel-job','source-entries':1,'source-inventory-sha256':seal,
               'vmlinux-sha256':hashlib.sha256(elf).hexdigest(),'vmlinux-bytes':64,'ELF64-AArch64':True}
        for mutation in [None,'ELF','inventory','job','count','version','boolean','extra','duplicate','symlink']:
            files={'vmlinux':bytes(elf),'source-inventory.json':json.dumps(entries).encode(),'native-state.json':json.dumps(state).encode()}
            if mutation=='ELF':files['vmlinux']=bytes(64)
            elif mutation=='inventory':files['source-inventory.json']=b'{}'
            elif mutation in ['job','count']:
                bad=dict(state);bad['job' if mutation=='job' else 'source-entries']='other' if mutation=='job' else 2;files['native-state.json']=json.dumps(bad).encode()
            elif mutation in ['version','boolean']:
                bad=dict(state);bad['version' if mutation=='version' else 'source-entries']=2 if mutation=='version' else True;files['native-state.json']=json.dumps(bad).encode()
            elif mutation=='extra':files['unexpected']=b'payload'
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/'debug.tar'
                with tarfile.open(path,'w') as archive:
                    for name,raw in files.items():
                        info=tarfile.TarInfo(name);info.size=len(raw)
                        if mutation=='symlink' and name=='vmlinux':info.type=tarfile.SYMTYPE;info.linkname='/outside';info.size=0;archive.addfile(info)
                        else:archive.addfile(info,io.BytesIO(raw))
                    if mutation=='duplicate':archive.addfile(tarfile.TarInfo('vmlinux'),io.BytesIO())
                if mutation:
                    with self.subTest(mutation=mutation),self.assertRaises(ValueError):API['verify'](path,'kernel-job',seal,1)
                else:self.assertEqual(API['verify'](path,'kernel-job',seal,1),state)


if __name__=='__main__':unittest.main()
