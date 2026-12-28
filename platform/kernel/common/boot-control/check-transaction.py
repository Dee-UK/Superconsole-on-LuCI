#!/usr/bin/env python3
"""Exercise actual transaction code with a memory backend and failure injection."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

BASE = Path(__file__).resolve().parent


def check(sanitize=True):
    source = (BASE/'transaction.c').read_text()
    changes = [
        ('error = b->lock(context);', 'error = 0;'),
        ('error = b->good(context, bank);', 'error = 0;'),
        ('error = b->good(context, j);', 'error = 0;'),
        ('if (memcmp(scratch, snapshot + j * g->erase_bytes, g->erase_bytes))',
         'if (0 && memcmp(scratch, snapshot + j * g->erase_bytes, g->erase_bytes))'),
        ('error = b->erase(context, bank);\n\t\tif (error)',
         'error = b->erase(context, bank);\n\t\tif (0 && error)'),
        ('if (!all_ff(scratch, g->erase_bytes))', 'if (0 && !all_ff(scratch, g->erase_bytes))'),
        ('error = b->program(context, bank, page, g->page_bytes);\n\t\tif (error)',
         'error = b->program(context, bank, page, g->page_bytes);\n\t\tif (0 && error)'),
        ('if (!expected_bank(scratch, page, g))', 'if (0 && !expected_bank(scratch, page, g))'),
        ('r->end_error = b->end(context);', 'r->end_error = 0;'),
        ('b->program(context, bank, page, g->page_bytes)', 'b->program(context, bank, page, g->erase_bytes)'),
        ('error = b->begin(context, g, &plan);\n\tif (error)\n\t\tgoto end;',
         'error = b->begin(context, g, &plan);\n\tif (error)\n\t\tgoto unlock;'),
    ]
    variants = [('actual', source), ('positive-errors', source)]
    for n, (old, new) in enumerate(changes):
        if source.count(old) != 1:
            raise ValueError('transaction mutation anchor differs: '+str(n))
        variants.append(('unsafe-'+str(n), source.replace(old, new)))
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for name in ['transaction.h', 'lk-ab0.h', 'lk-ab0.c', 'transaction-model.c']:
            (root/name).write_bytes((BASE/name).read_bytes())
        for name, text in variants:
            path = root/(name+'.c'); path.write_text(text); exe = root/name
            command = ['cc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror', '-fno-omit-frame-pointer']
            if sanitize: command += ['-fsanitize=address,undefined']
            if name == 'positive-errors': command += ['-DMODEL_ERROR=37']
            built = subprocess.run(command+[str(path), str(root/'lk-ab0.c'), str(root/'transaction-model.c'), '-o', str(exe)],
                                   text=True, capture_output=True, timeout=30)
            if built.returncode: raise ValueError('transaction fixture failed compilation: '+built.stderr)
            ran = subprocess.run([str(exe)], text=True, capture_output=True, timeout=30)
            if not name.startswith('unsafe-'):
                if ran.returncode or ran.stdout != 'PASS 10390 boot-control transaction cases; memory backend only\n':
                    raise ValueError('transaction fixture failed: '+name+': '+ran.stdout+ran.stderr)
            elif ran.returncode == 0 or 'FAIL line' not in ran.stderr:
                raise ValueError('unsafe transaction escaped or failed for an unrelated reason: '+name+': '+ran.stderr)
    files = ['lk-ab0.c', 'lk-ab0.h', 'transaction.c', 'transaction.h', 'transaction-model.c']
    return {'version': 1, 'work-packet': 'B-PLAT-02 / SC-KERNEL KR-11',
            'source-sha256': {n: hashlib.sha256((BASE/n).read_bytes()).hexdigest() for n in files},
            'actual-transaction-cases-per-error-sign': 10390, 'error-signs-tested': [-1, 1],
            'unsafe-controls-rejected': len(changes), 'sanitizers': sanitize,
            'scope': 'Common synchronous transaction executor with ordinary-memory backend and callback failures',
            'all-replicas-revalidated-before-every-erase': True,
            'erase-and-full-bank-program-readback-required': True,
            'first-error-stops-and-scope-revocation-is-attempted': True,
            'NAND-ECC-OOB-or-actual-power-loss-qualified': False,
            'native-write-transport-implemented': False, 'hardware-accessed': False,
            'frozen-cohort-changed': False, 'deployment-authorised': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--no-sanitize', action='store_true')
    args = parser.parse_args()
    if args.out.exists(): raise ValueError('preserve existing transaction evidence')
    args.out.write_text(json.dumps(check(not args.no_sanitize), indent=2)+'\n')
    print('PASS 20780 transaction cases/11 unsafe controls; memory backend only')
