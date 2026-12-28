#!/usr/bin/env python3
"""Package declared, verified cohort bytes canonically; never compile or deploy."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import runpy
import tarfile

sha=lambda raw:hashlib.sha256(raw).hexdigest()


def payloads(root,expected,excluded):
    if root.is_symlink() or any(p.is_symlink() for p in root.parents):raise ValueError('cohort source symlink')
    if set(expected)&set(excluded):raise ValueError('packaging exclusion hides a declared artifact')
    names=set(expected)-{'SHA256SUMS'}
    if {p.name for p in root.iterdir()}!=names|set(excluded):raise ValueError('undeclared or missing packaging input')
    output={}
    for name,digest in {**expected,**excluded}.items():
        if not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9._+-]*',name) or not re.fullmatch('[0-9a-f]{64}',digest):raise ValueError('invalid packaging identity')
        if name=='SHA256SUMS':continue
        p=root/name
        if not p.is_file() or p.is_symlink():raise ValueError('nonregular cohort artifact: '+name)
        raw=p.read_bytes()
        if sha(raw)!=digest:raise ValueError('cohort artifact differs: '+name)
        if name in names:output[name]=raw
    sums=''.join(expected[name]+'  '+name+'\n' for name in sorted(names)).encode()
    if expected.get('SHA256SUMS')!=sha(sums):raise ValueError('declared canonical sums differ')
    output['SHA256SUMS']=sums
    return output


def archive(output,data):
    # Validate names even when this helper is called without the CLI.
    if any(not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9._+-]*',n) for n in data):raise ValueError('unsafe cohort member')
    with output.open('xb') as fd,tarfile.open(fileobj=fd,mode='w',format=tarfile.USTAR_FORMAT) as tar:
        info=tarfile.TarInfo('cohort');info.type=tarfile.DIRTYPE;info.mode=0o755;tar.addfile(info)
        for name,raw in sorted(data.items()):
            info=tarfile.TarInfo('cohort/'+name);info.size=len(raw);info.mode=0o644;tar.addfile(info,io.BytesIO(raw))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--manifest',type=Path,required=True);p.add_argument('--artifacts',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    m=json.loads(a.manifest.read_text())
    runpy.run_path(str(Path(__file__).with_name('verify-artifacts.py')))['validate'](m)
    excluded=m['build'].get('packaging-excluded-artifacts',{})
    data=payloads(a.artifacts,m['artifacts'],excluded)
    archive(a.output,data)
    print(json.dumps({'cohort':m['cohort-id'],'sha256':sha(a.output.read_bytes()),'bytes':a.output.stat().st_size,
        'declared-artifacts':len(data),'excluded-but-independently-hash-verified':sorted(excluded),
        'scope':'Canonical packaging only; native compiler/ABI/reproduction and hardware gates remain separate'}))


if __name__=='__main__':main()
