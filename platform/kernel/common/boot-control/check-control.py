#!/usr/bin/env python3
"""Exercise the real request/query facade and existing transaction/media oracle."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

BASE = Path(__file__).resolve().parent


def check(sanitize=True):
    source = (BASE/'control.c').read_text()
    changes = [('if (authorised != 1)', 'if (0 && authorised != 1)'),
               ('bytes != 1 || *value', 'bytes != 1 || (0 && *value)'),
               ('!r || offset || !value || bytes != 1 || *value', '!r || (0 && offset) || !value || bytes != 1 || *value'),
               ('error = b->good(c->context, bank);', 'error = 0;'),
               ('*value = plan.write_count ? 1 : 0;', '*value = 0;'),
               ('b->unlock(c->context);', '(void)c;')]
    variants = [('actual', source), ('positive-errors', source)]
    for number, (old, new) in enumerate(changes):
        if source.count(old) != 1: raise ValueError('control mutation anchor differs: '+str(number))
        variants.append(('unsafe-'+str(number), source.replace(old, new)))
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for name in ['lk-ab0.h', 'lk-ab0.c', 'transaction.h', 'transaction.c',
                     'transaction-model.c', 'control.h', 'control-model.c']:
            (root/name).write_bytes((BASE/name).read_bytes())
        for name, text in variants:
            src = root/(name+'.c'); src.write_text(text); exe = root/name
            command = ['cc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror', '-fno-omit-frame-pointer']
            if sanitize: command += ['-fsanitize=address,undefined']
            if name == 'positive-errors': command += ['-DMODEL_ERROR=37']
            built = subprocess.run(command+[str(src), str(root/'transaction.c'), str(root/'lk-ab0.c'),
                                             str(root/'control-model.c'), '-o', str(exe)],
                                   capture_output=True, text=True, timeout=30)
            if built.returncode: raise ValueError('control fixture compilation failed: '+built.stderr)
            ran = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
            if not name.startswith('unsafe-'):
                if ran.returncode or ran.stdout != 'PASS 1068 boot-control request/query cases; memory backend only\n':
                    raise ValueError('control fixture failed: '+name+': '+ran.stdout+ran.stderr)
            elif ran.returncode == 0 or 'FAIL line' not in ran.stderr:
                raise ValueError('unsafe control escaped or failed for unrelated reason: '+name+': '+ran.stderr)
    files = ['control.c', 'control.h', 'control-model.c', 'native-nvmem.c', 'native-nvmem.h', 'Kconfig', 'Makefile']
    return {'version': 1, 'work-packet': 'B-PLAT-02 / SC-KERNEL KR-11',
            'source-sha256': {n: hashlib.sha256((BASE/n).read_bytes()).hexdigest() for n in files},
            'request-query-cases-per-error-sign': 1068, 'error-signs-tested': [-1, 1],
            'unsafe-controls-rejected': len(changes), 'sanitizers': sanitize,
            'one-byte-NVMEM-contract-version': 1, 'invalid-requests-touch-no-backend': True,
            'query-calls-no-write-scope-or-media-writer': True,
            'native-NVMEM-source-prepared': True, 'native-NVMEM-API-compiled': False,
            'native-NAND-transport-implemented': False, 'profile-or-Kbuild-activated': False,
            'ordinary-MTD-protection-changed': False, 'hardware-accessed': False,
            'frozen-cohort-changed': False, 'deployment-authorised': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--no-sanitize', action='store_true')
    args = parser.parse_args()
    if args.out.exists(): raise ValueError('preserve previous control evidence')
    args.out.write_text(json.dumps(check(not args.no_sanitize), indent=2)+'\n')
    print('PASS 2136 request/query cases and6 unsafe controls; memory backend only')
