#!/usr/bin/env python3
"""Read-only ELF/source inventory preservation from a successful pinned scbuild job."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import struct
import subprocess
import tarfile

COMPOSE=runpy.run_path(str(Path(__file__).resolve().parents[1]/'source/compose.py'))
sha=lambda raw:hashlib.sha256(raw).hexdigest()
MEMBERS={'vmlinux','source-inventory.json','native-state.json'}


def verify(path,job,inventory,count):
    with tarfile.open(path) as archive:
        members=archive.getmembers()
        if (len(members)!=3 or {m.name for m in members}!=MEMBERS
                or any(not m.isfile() or m.size>2*1024**3 for m in members)):
            raise ValueError('unexpected native debug archive members')
        state=json.load(archive.extractfile('native-state.json'))
        entries=json.load(archive.extractfile('source-inventory.json'))
        raw=archive.extractfile('vmlinux').read()
    fields={'version','job','source-entries','source-inventory-sha256','vmlinux-sha256','vmlinux-bytes','ELF64-AArch64'}
    if (set(state)!=fields or type(state['version']) is not int or state['version']!=1
            or type(state['source-entries']) is not int or type(state['vmlinux-bytes']) is not int
            or state['job']!=job or state['source-entries']!=count or len(entries)!=count
            or state['source-inventory-sha256']!=inventory or COMPOSE['identity'](entries)!=inventory
            or state['vmlinux-sha256']!=sha(raw) or state['vmlinux-bytes']!=len(raw)
            or state['ELF64-AArch64'] is not True or len(raw)<64
            or raw[:7]!=b'\x7fELF\x02\x01\x01' or struct.unpack_from('<HHI',raw,16) not in [(2,183,1),(3,183,1)]):
        raise ValueError('native debug identity/content differs')
    return state


CODE=r'''from pathlib import Path
import hashlib,io,json,runpy,struct,sys,tarfile
job,expected,count=sys.argv[1:];j=Path('/build/jobs')/job
api=runpy.run_path(str(j/'work/recipe/src/platform/kernel/common/source/compose.py'))
entries=api['inventory'](j/'work/source/linux');seal=api['identity'](entries)
assert seal==expected and len(entries)==int(count),'unexpected complete prepared source'
raw=(j/'work/output/vmlinux').read_bytes()
assert raw[:7]==b'\x7fELF\x02\x01\x01' and struct.unpack_from('<HHI',raw,16) in [(2,183,1),(3,183,1)]
state={'version':1,'job':job,'source-entries':len(entries),'source-inventory-sha256':seal,
 'vmlinux-sha256':hashlib.sha256(raw).hexdigest(),'vmlinux-bytes':len(raw),'ELF64-AArch64':True}
files={'vmlinux':raw,'source-inventory.json':(json.dumps(entries,sort_keys=True,indent=2)+'\n').encode(),
 'native-state.json':(json.dumps(state,indent=2)+'\n').encode()}
with tarfile.open(fileobj=sys.stdout.buffer,mode='w|',format=tarfile.USTAR_FORMAT) as archive:
 for name,payload in sorted(files.items()):
  member=tarfile.TarInfo(name);member.size=len(payload);member.mode=0o600
  archive.addfile(member,io.BytesIO(payload))
'''


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--job',required=True);p.add_argument('--source-inventory',required=True)
    p.add_argument('--source-entries',type=int,required=True)
    p.add_argument('--build-root',type=Path,default=Path.home()/'SuperConsole')
    p.add_argument('--output',type=Path,required=True);p.add_argument('--state',type=Path,required=True);a=p.parse_args()
    if (not re.fullmatch('[a-z0-9][a-z0-9_-]+',a.job) or not re.fullmatch('[a-f0-9]{64}',a.source_inventory)
            or not 1<=a.source_entries<=1000000 or a.output.exists() or a.state.exists()):raise ValueError('invalid/fresh native capture arguments required')
    j=json.loads((a.build_root/'control/jobs'/a.job/'job.json').read_text())
    if (j['status']!='succeeded' or not j.get('pinned') or not j.get('archived',{}).get('verified_by')
            or j['spec']['source']['dirty'] is not False):raise ValueError('successful clean pinned NAS-verified job required')
    with a.output.open('xb') as output:
        subprocess.run(['limactl','shell','scbuild','--','nice','-n','19','python3','-I','-c',CODE,
            a.job,a.source_inventory,str(a.source_entries)],env=dict(os.environ,LIMA_HOME=str(a.build_root/'lima')),stdout=output,check=True)
    state=verify(a.output,a.job,a.source_inventory,a.source_entries)
    with a.state.open('x') as target:target.write(json.dumps(state,indent=2)+'\n')
    print(json.dumps({'state':state,'debug-archive':str(a.output),'bytes':a.output.stat().st_size,'sha256':sha(a.output.read_bytes())}))
