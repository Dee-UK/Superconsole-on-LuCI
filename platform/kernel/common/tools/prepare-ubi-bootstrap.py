#!/usr/bin/env python3
"""Replace only the pinned bootstrap's init and add owned policy/profile files."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import stat
import subprocess

SOURCE_SHA='5914f996862c041288465d17a50edca7b204926ff1f6d8efe1a0b54f8d0b8f09'

def records(raw):
    result=[];names=set();pos=0
    while pos+110<=len(raw):
        h=raw[pos:pos+110]
        if h[:6]!=b'070701':raise ValueError('unexpected CPIO format')
        f=[int(h[6+i*8:14+i*8],16) for i in range(13)];size,length=f[6],f[11]
        start=pos+110;end=start+length
        if length<1 or end>len(raw) or raw[end-1]!=0:raise ValueError('CPIO name range')
        name=raw[start:end-1].decode();start=(end+3)&~3;end=start+size
        if end>len(raw):raise ValueError('CPIO data range')
        data=raw[start:end];pos=(end+3)&~3
        if name=='TRAILER!!!':return result
        path=PurePosixPath(name)
        if path.is_absolute() or '..' in path.parts or name in names:raise ValueError('unsafe or repeated CPIO member')
        names.add(name);result.append([name,f,data])
    raise ValueError('missing CPIO trailer')

def archive(rows):
    result=bytearray()
    for name,f,data in rows+[['TRAILER!!!',[0]*13,b'']]:
        f=list(f);name=name.encode()+b'\0';f[6]=len(data);f[11]=len(name);f[12]=0
        result+=b'070701'+''.join(f'{v:08x}' for v in f).encode()+name
        result+=b'\0'*((-len(result))%4);result+=data;result+=b'\0'*((-len(result))%4)
    result+=b'\0'*((-len(result))%512)
    return bytes(result)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('source','init','policy','profile','output','receipt'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists() or a.receipt.exists():raise ValueError('output exists')
    original=a.source.read_bytes()
    if hashlib.sha256(original).hexdigest()!=SOURCE_SHA:raise ValueError('bootstrap source identity differs')
    rows=records(original);before={n:(list(f),d) for n,f,d in rows}
    if 'init' not in before or 'sbin/e5-ubi-a-arm' not in before:raise ValueError('required bootstrap member absent')
    for script in (a.init,a.policy,a.profile):subprocess.run(['sh','-n',str(script)],check=True)
    changes={'init':a.init.read_bytes(),'lib/kernel-bootstrap/ubi-policy.sh':a.policy.read_bytes(),'etc/kernel-bootstrap/profile':a.profile.read_bytes()}
    for row in rows:
        if row[0]=='init':row[2]=changes['init']
    inode=max(f[0] for _,f,_ in rows)+1
    for name,data in [('lib/kernel-bootstrap',None),('etc/kernel-bootstrap',None),*list(changes.items())[1:]]:
        if name in before:raise ValueError('unexpected policy member already present')
        mode=stat.S_IFDIR|0o755 if data is None else stat.S_IFREG|0o644
        f=[inode,mode,0,0,2 if data is None else 1,0,0,0,0,0,0,0,0];inode+=1;rows.append([name,f,data or b''])
    output=archive(rows);after={n:(f,d) for n,f,d in records(output)}
    for name,(f,data) in before.items():
        if name!='init' and after[name]!=(f,data):raise ValueError('unrelated bootstrap member changed')
    with a.output.open('xb') as f:f.write(output)
    a.receipt.write_text(json.dumps({'boot-contract-version':1,'source-sha256':SOURCE_SHA,'output-sha256':hashlib.sha256(output).hexdigest(),'changed-members':['init'],'added-members':sorted(set(after)-set(before)),'owned-inputs':{n:hashlib.sha256(d).hexdigest() for n,d in changes.items()},'preserved-members':len(before)-1,'root-integrity':'static UBI CRC checked before write arming; no fixed root hash','hardware-qualified':False},indent=2)+'\n')
