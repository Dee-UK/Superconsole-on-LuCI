#!/usr/bin/env python3
"""Exercise the actual common record planner, never NAND or a device API."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

BASE = Path(__file__).resolve().parent
sha = lambda b: hashlib.sha256(b).hexdigest()


def check(sanitize=True):
    source = (BASE/'lk-ab0.c').read_text()
    empty = '\tfor (i = 0; i < g->copies; i++)\n\t\tif (next.erased_mask & (1U << i))\n\t\t\tnext.order[next.write_count++] = i;\n'
    valid = '\tfor (i = 0; i < g->copies; i++)\n\t\tif ((wanted & next.valid_mask) & (1U << i))\n\t\t\tnext.order[next.write_count++] = i;\n'
    changes = [('next.target[retry] = 0;', 'next.target[priority] = 0;'),
               ('if (good_banks != all)', 'if (good_banks != all && 0)'),
               ('if (j != retry && record[j] != reference[j])', 'if (0 && j != retry && record[j] != reference[j])'),
               ('!(g->allowed_slots & (1U << booted_slot))', '(0 && !(g->allowed_slots & (1U << booted_slot)))'),
               ('!erased(bank, g->record_offset)', '(0 && !erased(bank, g->record_offset))'),
               (empty+valid, valid+empty)]
    variants = [('actual', source)]
    for n, (old, new) in enumerate(changes):
        if source.count(old) != 1: raise ValueError('boot-control mutation anchor differs')
        variants.append(('unsafe-'+str(n), source.replace(old, new)))
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root/'lk-ab0.h').write_bytes((BASE/'lk-ab0.h').read_bytes())
        (root/'model.c').write_bytes((BASE/'plan-model.c').read_bytes())
        for name, text in variants:
            path = root/(name+'.c'); path.write_text(text); exe = root/name
            cmd = ['cc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror', '-fno-omit-frame-pointer']
            if sanitize: cmd += ['-fsanitize=address,undefined']
            built = subprocess.run(cmd+[str(path), str(root/'model.c'), '-o', str(exe)], text=True, capture_output=True, timeout=30)
            if built.returncode: raise ValueError('planner model failed compilation: '+built.stderr)
            ran = subprocess.run([str(exe)], text=True, capture_output=True, timeout=30)
            if name == 'actual':
                if ran.returncode or ran.stdout != 'PASS 9416 boot-control planner cases; ordinary-memory erase/program prefixes only\n':
                    raise ValueError('common planner failed: '+ran.stdout+ran.stderr)
            elif ran.returncode == 0 or 'FAIL line' not in ran.stderr:
                raise ValueError('unsafe planner variant escaped or failed for an unrelated reason: '+name)
    return {'version': 1, 'work-packet': 'B-PLAT-02 / SC-KERNEL KR-11',
            'source-sha256': {n: sha((BASE/n).read_bytes()) for n in ['lk-ab0.c', 'lk-ab0.h', 'plan-model.c']},
            'actual-planner-cases': 9416, 'unsafe-controls-rejected': 6, 'sanitizers': sanitize,
            'scope': 'Read-only record planning and ordinary-memory erase/program-prefix invariant',
            'other-slot-and-opaque-record-bytes-preserved': True,
            'one-known-valid-record-survives-every-modeled-erase-prefix': True,
            'NAND-ECC-OOB-or-actual-power-loss-qualified': False,
            'native-write-transport-implemented': False, 'hardware-accessed': False,
            'frozen-cohort-changed': False, 'deployment-authorised': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True); p.add_argument('--no-sanitize', action='store_true')
    a = p.parse_args()
    if a.out.exists(): raise ValueError('preserve existing planner evidence')
    a.out.write_text(json.dumps(check(not a.no_sanitize), indent=2)+'\n')
    print('PASS 9416 common planner cases/six unsafe controls; no device I/O')
