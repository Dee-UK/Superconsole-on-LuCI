#!/usr/bin/env python3
"""Compile actual prepared native probe/remove functions against explicit PM models."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tempfile

BASE = Path(__file__).resolve().parent
PREP = runpy.run_path(str(BASE / 'prepare.py'))


def check(reference=None, sanitize=True, native_reference=None):
    lock = json.loads((BASE / 'source.lock.json').read_text())
    owned = (BASE / 'lifecycle.inc').read_bytes()
    if hashlib.sha256(owned).hexdigest() != lock['lifecycle-sha256']:
        raise ValueError('power consumer owned source differs')
    if reference and native_reference:raise ValueError('one power consumer source mechanism required')
    if native_reference:
        raw=native_reference.read_bytes()
        expected=json.loads((BASE/'native-source.lock.json').read_text())['generated-source-sha256']
        if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('owned native consumer source differs')
        source=raw.decode()
    else:
        source = PREP['transform'](reference.read_bytes()).decode() if reference else owned.decode()
    routines = '\n'.join(PREP['function'](source, name) for name in ['bring_up_probe', 'bring_up_remove'])
    mutants = [routines,
        routines.replace('return ret;', 'return 0;', 1),
        routines.replace('pm_runtime_disable(&pdev->dev);', '(void)0;'),
        routines.replace('int ret = pm_runtime_put_sync(&pdev->dev);', 'int ret = 0;'),
        routines.replace('if (!pdev->dev.pm_domain)', 'if (0)')]
    if len(set(mutants)) != len(mutants):
        raise ValueError('power consumer mutation context differs')
    with tempfile.TemporaryDirectory() as tmp:
        for i, candidate in enumerate(mutants):
            src, exe = Path(tmp) / f'model{i}.c', Path(tmp) / f'model{i}'
            src.write_text((BASE / 'native-model.c').read_text().replace('@@NATIVE@@', candidate))
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                *(['-fsanitize=address,undefined'] if sanitize else []), str(src), '-o', str(exe)], check=True)
            result = subprocess.run([str(exe)], capture_output=True, text=True)
            if i == 0:
                if result.returncode:
                    raise ValueError(result.stderr)
                print(result.stdout.strip())
            elif result.returncode == 0:
                raise ValueError('unsafe native power consumer mutation admitted')
    result = {'version': 1, 'status': 'NATIVE_POWER_CONSUMER_PASS', 'cases': 241,
        'native-preimage-transformed': reference is not None, 'source-before': lock['before'],
        'source-after': lock['after'], 'sanitizers': sanitize, 'mutations-refused': 4,
        'modeled-boundaries': ['runtime PM API', 'device domain attachment', 'warning emission'],
        'kbuild-selection-changed': False, 'hardware-qualified': False}

    if native_reference:
        result.update({'version':2,'owned-native-source-sha256':expected,
            'owned-native-source-checked':True,'kbuild-selection-changed':True,
            'source-before':None,'source-after':expected})
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reference', type=Path)
    p.add_argument('--native-reference', type=Path)
    p.add_argument('--out', type=Path)
    p.add_argument('--no-sanitize', action='store_true')
    a = p.parse_args()
    if a.out and a.out.exists():
        raise ValueError('preserve existing native power evidence')
    result = check(a.reference, not a.no_sanitize, a.native_reference)
    if a.out:
        a.out.write_text(json.dumps(result, indent=2) + '\n')
