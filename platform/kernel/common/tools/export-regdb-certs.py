#!/usr/bin/env python3
"""Export the exact built-in regulatory certificate inputs for consumer verification."""
import argparse
import hashlib
import json
from pathlib import Path
import re

def certificate(raw):
    text=re.sub(r'/\*.*?\*/','',raw.decode(),flags=re.S)
    if re.sub(r'0x[0-9a-fA-F]{2}|[\s,]','',text):raise ValueError('non-literal certificate input')
    b=bytes(int(v,16) for v in re.findall(r'0x([0-9a-fA-F]{2})',text))
    if len(b)<4 or b[0]!=0x30:raise ValueError('certificate is not DER sequence')
    n=b[1]&127
    if b[1]&128:
        if n==0 or n>4:raise ValueError('invalid DER length')
        size=int.from_bytes(b[2:2+n],'big');header=2+n
    else:size=n;header=2
    if size+header!=len(b):raise ValueError('DER size differs')
    return b

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('tree','config','output'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();config=a.config.read_text().splitlines()
    if 'CONFIG_CFG80211_USE_KERNEL_REGDB_KEYS=y' not in config:raise ValueError('built-in regulatory keys not selected')
    if any(l.startswith('CONFIG_CFG80211_EXTRA_REGDB_KEYDIR=') and l!='CONFIG_CFG80211_EXTRA_REGDB_KEYDIR=""' for l in config):raise ValueError('external regulatory key directory requires explicit inventory')
    if a.output.exists():raise ValueError('output exists')
    pending={};rows=[]
    for source in sorted((a.tree/'net/wireless/certs').glob('*.hex')):
        if source.is_symlink():raise ValueError('symlink certificate')
        raw=source.read_bytes();der=certificate(raw);name='regdb-'+source.stem+'.der';pending[name]=der
        rows.append({'source':source.relative_to(a.tree).as_posix(),'source-sha256':hashlib.sha256(raw).hexdigest(),'artifact':name,'sha256':hashlib.sha256(der).hexdigest()})
    if not pending:raise ValueError('empty regulatory key inventory')
    a.output.mkdir()
    for name,der in pending.items():(a.output/name).write_bytes(der)
    (a.output/'regdb-certificates.json').write_text(json.dumps({'schema':1,'config-sha256':hashlib.sha256(a.config.read_bytes()).hexdigest(),'certificates':rows,'scope':'exact kernel built-in key inputs; consumers must verify regulatory.db.p7s cryptographically'},indent=2)+'\n')
