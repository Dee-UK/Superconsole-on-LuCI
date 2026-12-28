#!/usr/bin/env python3
"""Run actual NAND scope/backend and common transaction with memory IO faults."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import tempfile

BASE=Path(__file__).resolve().parent


def guards(reference):
    prep=runpy.run_path(str(BASE/'prepare-transport.py'))
    lock=json.loads((BASE/'transport-source.lock.json').read_text())
    result=[]
    for name,operation in [('core/core_io.c','core'),('core/e5-nand-safe-core.inc','write'),('core/e5-nand-ubi-erase.inc','erase')]:
        raw=(reference/name).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=lock['original'][name]:raise ValueError('guard source reference differs')
        if operation=='core':raw=prep['READ']['transform'](raw)
        source=prep['transform'](name,raw).decode()
        if hashlib.sha256(source.encode()).hexdigest()!=lock['transforms'][name]['after']:raise ValueError('guard postimage differs')
        if operation=='core':
            for entry,signature in [('nandx_write','u64 offset, size_t len, u8 *data, u8 *oob'),('nandx_erase','u64 offset, size_t len')]:
                start=source.index('int '+entry+'(');start=source.index('\tif (!len)',start);end=source.index('\tif (!nandx->ecc_en',start)
                result.append('static int '+entry+'_guard('+signature+') {\n'+source[start:end]+'return 0;\n}')
        else:
            start=source.index('\t\tif (!((ops[i].row');end=source.index('\n',source.index('return -EROFS;',start))
            result.append('static int '+operation+'_guard(struct nand_ops *ops, int count) { unsigned int i=0;\n'+source[start:end]+'\nreturn 0;\n}')
    return '\n'.join(result)


def check(sanitize=True,reference=None):
    scope=(BASE/'scope.inc').read_text().replace('#include "lk-ab0-scope.h"','')
    backend=(BASE/'backend.inc').read_text()
    for name in ['lk-ab0-scope.h','lk-ab0-nandx.h','native-nvmem.h']:
        backend=backend.replace('#include "'+name+'"','')
    fragments=guards(reference) if reference else ''
    variants=[('actual',scope,backend),
              ('unsafe-task',scope.replace('return nandx_ab0_scope.owner == current;','return nandx_ab0_scope.owner != NULL;'),backend),
              ('unsafe-payload',scope.replace('if (data[i] != expected)','if (0 && data[i] != expected)'),backend),
              ('unsafe-revocation',scope.replace('memset(&nandx_ab0_scope, 0, sizeof(nandx_ab0_scope));','nandx_ab0_scope.operation = NANDX_AB0_NONE;'),backend),
              ('unsafe-error',scope,backend.replace('return ret ? (ret < 0 ? ret : -EIO) : 0;','return 0;',1))]
    if reference:variants.append(('unsafe-legacy-arm',scope,backend))
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory)
        for name in ['lk-ab0.h','lk-ab0.c','transaction.h','transaction.c']:
            (root/name).write_bytes((BASE.parent/name).read_bytes())
        (root/'lk-ab0-scope.h').write_bytes((BASE/'scope.h').read_bytes())
        cases=None
        for name,owned_scope,owned_backend in variants:
            active_fragments=fragments
            if name=='unsafe-legacy-arm':active_fragments=fragments.replace('atomic_read(&e5_ubi_a_armed)', '1')
            source=(BASE/'transport-model.c').read_text().replace('/* SCOPE */',owned_scope).replace('/* GUARDS */',active_fragments).replace('/* BACKEND */',owned_backend)
            c=root/(name+'.c');exe=root/name;c.write_text(source)
            built=subprocess.run(['cc','-std=c11','-O1','-Wall','-Wextra','-Werror','-DCONFIG_SC_LK_AB0_NANDX=1',
                                  *(['-DNATIVE_GUARD_SOURCE'] if reference else []),
                                  *(['-fsanitize=address,undefined'] if sanitize else []),str(c),str(root/'lk-ab0.c'),str(root/'transaction.c'),'-o',str(exe)],capture_output=True,text=True,timeout=30)
            if built.returncode:raise ValueError('transport fixture compilation: '+built.stderr)
            ran=subprocess.run([str(exe)],capture_output=True,text=True,timeout=60)
            marker=re.search(r'^PASS NANDX_TRANSPORT (\d+) cases;',ran.stdout,re.M)
            if name=='actual':
                if ran.returncode or not marker:raise ValueError('actual transport failed: '+ran.stderr)
                cases=int(marker[1])
            elif not ran.returncode:raise ValueError('unsafe transport admitted: '+name)
    return {'version':1,'actual-scope-backend-transaction-cases':cases,'unsafe-controls-rejected':len(variants)-1,
            'actual-high-level-and-engine-guard-fragments-exercised':reference is not None,
            'source-sha256':{n:hashlib.sha256((BASE/n).read_bytes()).hexdigest() for n in ['scope.h','scope.inc','backend.inc','transport-model.c']},
            'sanitizers':sanitize,'PM-BBT-NAND-and-physical-erased-checks':'modeled boundaries; read preflight separately qualified',
            'native-NAND-transport-source-implemented':True,'physical-media-qualified':False,'hardware-accessed':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--no-sanitize',action='store_true');p.add_argument('--reference',type=Path);p.add_argument('--out',type=Path);a=p.parse_args();r=check(not a.no_sanitize,a.reference)
    if a.out:
        if a.out.exists():raise ValueError('preserve previous transport evidence')
        a.out.write_text(json.dumps(r,indent=2)+'\n')
    print(f"PASS {r['actual-scope-backend-transaction-cases']} actual transport cases and {r['unsafe-controls-rejected']} controls")
