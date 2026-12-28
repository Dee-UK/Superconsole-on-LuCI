#!/usr/bin/env python3
"""Prepare MT6990 from pinned pristine Linux plus explicit, unreconciled deltas.

Fresh output directories only. Inputs and accepted original workspaces are never
changed. No source tree, board binding or compilation implies hardware admission.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path, PurePosixPath
import posixpath
import runpy
import tarfile

BASE=Path(__file__).resolve().parents[1]
SHARED=BASE.parent/'common/source/compose.py'
common=runpy.run_path(str(SHARED))

def file_sha(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1048576),b''):h.update(chunk)
    return h.hexdigest()

def fresh(path):
    if path.exists() or path.is_symlink() or any(p.is_symlink() for p in path.parents):
        raise ValueError('fresh non-symlink output required: '+str(path))
    path.mkdir(parents=True)

def member_name(name,prefix):
    if name.rstrip('/')==prefix.rstrip('/'):return ''
    if not name.startswith(prefix):raise ValueError('unexpected archive prefix')
    n=name[len(prefix):].rstrip('/');p=PurePosixPath(n)
    if not n or p.is_absolute() or '..' in p.parts or p.as_posix()!=n:
        raise ValueError('unsafe source member')
    return n

def extract_pristine(archive,tree,prefix):
    fresh(tree);seen=set()
    with tarfile.open(archive,'r:xz') as tar:
        for m in tar:
            n=member_name(m.name,prefix)
            if not n:continue
            if n in seen:raise ValueError('duplicate pristine source member')
            seen.add(n);p=common['safe_file'](tree,n)
            if m.isdir():p.mkdir(parents=True,exist_ok=True);p.chmod(0o755)
            elif m.isfile():
                if m.mode & ~0o777:raise ValueError('special source permission')
                p.parent.mkdir(parents=True,exist_ok=True)
                with p.open('xb') as out,tar.extractfile(m) as source:
                    for chunk in iter(lambda:source.read(1048576),b''):out.write(chunk)
                p.chmod(m.mode & 0o755)
            elif m.issym():
                resolved=posixpath.normpath(posixpath.join(posixpath.dirname(n),m.linkname))
                if m.linkname.startswith('/') or resolved=='..' or resolved.startswith('../'):
                    raise ValueError('escaping source symlink')
                p.parent.mkdir(parents=True,exist_ok=True);p.symlink_to(m.linkname)
            else:raise ValueError('special source member')

def extract_delta(archive,overlay,lock):
    fresh(overlay);wanted={n:r['reference'] for n,r in lock['files'].items() if r['reference'] is not None};seen=set();references=[]
    with tarfile.open(archive,'r:gz') as tar:
        for m in tar:
            if not m.name.startswith(lock['reference']['member-prefix']):continue
            n=member_name(m.name,lock['reference']['member-prefix'])
            if not n or m.isdir():continue
            if n in seen:raise ValueError('duplicate reference source member')
            seen.add(n)
            # Observe all kernel build/source text, excluding the installed UAPI
            # copy itself. A literal consumer needs explicit review before omission.
            scan=not n.startswith('user_headers/') and (n.endswith(('.c','.h','.mk')) or PurePosixPath(n).name in ('Makefile','Kbuild'))
            raw=None
            if scan or n in wanted:
                if not m.isfile():
                    if n in wanted:raise ValueError('delta source type differs')
                else:raw=tar.extractfile(m).read()
            if scan and raw is not None and b'user_headers' in raw:references.append(n)
            if n not in wanted:continue
            row=wanted[n]
            if row['type']!='file' or raw is None or m.mode!=row['mode'] or hashlib.sha256(raw).hexdigest()!=row['sha256']:
                raise ValueError('delta source differs: '+n)
            p=common['safe_file'](overlay,n);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);p.chmod(row['mode'])
    if references:raise ValueError('installed-header consumer requires review: '+repr(references))
    if not set(wanted)<=seen:raise ValueError('missing declared reference source')
    return {'selected-reference-files':len(wanted),'installed-header-literal-consumers':references}

def prepare(upstream,reference,tree,overlay):
    lock_raw=(BASE/'bsp-overlay.lock.json').read_bytes();lock=json.loads(lock_raw);plan_raw=(BASE/'composition-plan.json').read_bytes();plan=json.loads(plan_raw)
    if file_sha(upstream)!=lock['upstream']['sha256'] or file_sha(reference)!=lock['reference']['sha256']:
        raise ValueError('source archive digest differs')
    # Plan coverage is validated before any output extraction.
    common['components'](lock,plan)
    extract_pristine(upstream,tree,lock['upstream']['member-prefix'])
    delta=extract_delta(reference,overlay,lock)
    result=common['compose'](tree,overlay,lock,plan)
    result.update(schema=1,work_packet='B-KRN-20',lock_sha256=hashlib.sha256(lock_raw).hexdigest(),composition_plan_sha256=hashlib.sha256(plan_raw).hexdigest(),
        recipe_sha256=file_sha(Path(__file__)),common_recipe_sha256=file_sha(SHARED),upstream=lock['upstream'],reference=lock['reference'],
        excluded_reference_entries=len(lock['source-exclusions']),deleted_pristine_files=sum(r['reference'] is None for r in lock['files'].values()),
        delta_inventory=delta,scope='Exact source composition with residual deltas explicitly unreconciled; not a kernel/board/firmware qualification',
        compiled=False,hardware_qualified=False,deployment_authorised=False)
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('upstream','reference','tree','overlay','receipt'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args()
    if not sys.platform.startswith('linux'):raise ValueError('Full source preparation requires the existing case-sensitive scbuild Linux worker; unit fixtures can run on the host')
    if a.receipt.exists():raise ValueError('receipt already exists')
    result=prepare(a.upstream,a.reference,a.tree,a.overlay);a.receipt.write_text(json.dumps(result,indent=2)+'\n')
