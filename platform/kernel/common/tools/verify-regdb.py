#!/usr/bin/env python3
"""Verify a detached regulatory database signature against exact cohort key artifacts."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
BASE=Path(__file__).resolve().parent

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('manifest','artifacts','database','signature','output'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError('output exists')
    spec=importlib.util.spec_from_file_location('artifacts',BASE/'verify-artifacts.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    manifest=json.loads(a.manifest.read_text());module.verify(manifest,a.artifacts)
    policy=json.loads((a.artifacts/'regdb-certificates.json').read_text())
    if policy['config-sha256']!=sha(a.artifacts/'kernel.config'):raise ValueError('certificate policy from another kernel')
    openssl=shutil.which('openssl')
    if not openssl:raise ValueError('existing OpenSSL required')
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp);trusted=root/'kernel-trust.pem';trusted.write_bytes(b'');keys=[]
        for row in policy['certificates']:
            name=row['artifact']
            if not re.fullmatch(r'regdb-[A-Za-z0-9_-]+\.der',name):raise ValueError('unsafe certificate name')
            cert=a.artifacts/name
            if name not in manifest['artifacts'] or sha(cert)!=row['sha256']:raise ValueError('certificate identity differs')
            r=subprocess.run([openssl,'x509','-inform','DER','-in',str(cert),'-outform','PEM'],capture_output=True,check=True)
            with trusted.open('ab') as f:f.write(r.stdout)
            keys.append(row['sha256'])
        if not keys:raise ValueError('empty kernel trust inventory')
        def verify(database,signature):
            return subprocess.run([openssl,'cms','-verify','-binary','-inform','DER','-in',str(signature),'-content',str(database),
                '-nointern','-noverify','-certfile',str(trusted),'-out',str(root/'verified-content')],capture_output=True)
        if verify(a.database,a.signature).returncode:raise ValueError('regulatory signature does not match exact kernel keys/content')
        for source,name in [(a.database,'database'),(a.signature,'signature')]:
            raw=bytearray(source.read_bytes())
            if not raw:raise ValueError('empty regulatory input')
            raw[-1]^=1;bad=root/name;bad.write_bytes(raw)
            result=verify(bad,a.signature) if name=='database' else verify(a.database,bad)
            if result.returncode==0:raise ValueError('corrupted regulatory '+name+' accepted')
    a.output.write_text(json.dumps({'schema':1,'cohort-id':manifest['cohort-id'],'config-sha256':policy['config-sha256'],
        'database-sha256':sha(a.database),'signature-sha256':sha(a.signature),'kernel-certificates-sha256':keys,
        'signature-valid':True,'embedded-signer-certificates-trusted':False,'negative-controls':['modified-database-rejected','modified-signature-rejected'],
        'openssl-sha256':sha(Path(openssl).resolve()),'scope':'detached signature/content against the exact cohort keys; no hardware operation'},indent=2)+'\n')
