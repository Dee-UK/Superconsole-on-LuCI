#!/usr/bin/env python3
"""Compose the pinned BSP delta onto verified K1 source; never copy a generated tree wholesale."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat



def digest(raw): return hashlib.sha256(raw).hexdigest()


def identity(rows):
    return digest(json.dumps(rows,sort_keys=True,separators=(',',':')).encode())


def inventory(root):
    if root.is_symlink() or not root.is_dir():raise ValueError('invalid source root')
    result={}
    for folder, dirs, files in os.walk(root,followlinks=False):
        for name in dirs[:]:
            p=Path(folder)/name
            if p.is_symlink():files.append(name);dirs.remove(name)
        for name in files:
            p=Path(folder)/name;n=p.relative_to(root).as_posix()
            if p.is_symlink():result[n]={'target':os.readlink(p),'type':'symlink'}
            elif p.is_file():result[n]={'sha256':digest(p.read_bytes()),'mode':stat.S_IMODE(p.stat().st_mode),'type':'file'}
            else:raise ValueError('special source entry: '+n)
    return result


def safe_file(root,name):
    if root.is_symlink() or not root.is_dir():raise ValueError('invalid source root')
    n=PurePosixPath(name)
    if n.is_absolute() or '..' in n.parts or str(n)!=name:raise ValueError('unsafe source name')
    p=root
    for part in n.parts:
        p=p/part
        if p.is_symlink():raise ValueError('symlink in overlay path: '+name)
    return p


def components(lock, plan):
    if plan.get('schema') != 1 or not plan.get('components'):
        raise ValueError('invalid composition plan')
    seen = set(); ids = set()
    for row in plan['components']:
        if row['id'] in ids or not row['files'] or not row.get('scope') or not row.get('qualification'):
            raise ValueError('invalid or repeated component')
        ids.add(row['id'])
        for name in row['files']:
            if name in seen or name not in lock['files']:
                raise ValueError('repeated or unknown component source: '+name)
            seen.add(name)
    if seen != set(lock['files']):
        raise ValueError('composition plan omits BSP inputs')
    return plan['components']


def compose(tree,reference,lock,plan=None):
    stages = components(lock,plan) if plan is not None else [
        {'id':'reference-bsp','scope':'unreconciled','files':list(lock['files'])}]
    before=inventory(tree)
    if identity(before)!=lock['generic_inventory_sha256']:
        raise ValueError('complete generic tree inventory differs')
    pending={}
    for name,row in lock['files'].items():
        if before.get(name)!=row['generic']:raise ValueError('preimage differs: '+name)
        if row['reference'] is None:
            if not row['generic'] or row['generic']['type'] != 'file':
                raise ValueError('only declared regular source deletion is supported: '+name)
            safe_file(tree,name)
            pending[name]=None
            continue
        if row['reference']['type'] != 'file':
            raise ValueError('BSP replacement must be a regular file: '+name)
        p=safe_file(reference,name);raw=p.read_bytes()
        if digest(raw)!=row['reference']['sha256'] or stat.S_IMODE(p.stat().st_mode)!=row['reference']['mode']:
            raise ValueError('BSP input differs: '+name)
        safe_file(tree,name)
        pending[name]=raw
    # Validate the prospective full tree before the first mutation.
    expected=dict(before)
    for name,row in lock['files'].items():
        if row['reference'] is None:expected.pop(name)
        else:expected[name]=row['reference']
    if identity(expected)!=lock['composed_inventory_sha256']:
        raise ValueError('composition inventory differs')
    applied = []; current = dict(before)
    for stage in stages:
        preimage = identity(current)
        for name in stage['files']:
            p=safe_file(tree,name)
            if pending[name] is None:
                p.unlink()
                current.pop(name)
            else:
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_bytes(pending[name]);p.chmod(lock['files'][name]['reference']['mode'])
                current[name] = lock['files'][name]['reference']
        applied.append({'component':stage['id'],'scope':stage['scope'],
                        'files':len(stage['files']),'before_inventory_sha256':preimage,
                        'after_inventory_sha256':identity(current)})
    after=inventory(tree)
    if identity(after)!=lock['composed_inventory_sha256']:
        raise ValueError('written source inventory differs')
    return {'generic_inventory_sha256':identity(before),'composed_inventory_sha256':identity(after),
            'source_files':len(after),'overlay_files':len(pending),'components':applied}

