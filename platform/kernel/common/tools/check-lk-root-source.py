#!/usr/bin/env python3
"""Exercise pinned native LK slot hooks; finalization/storage/security remain separate."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tempfile

BASE = Path(__file__).resolve().parent


def routine(text):
    head = 'static void bootctrl_init(uint level)'
    if text.count(head) != 1:
        raise ValueError('ambiguous native LK slot hook')
    start = text.index(head)
    end = text.index('\n}\n', start) + 3
    return text[start:end]


def check(source, lock, contract, model, sanitize=True):
    for name, value in lock['files'].items():
        p = source / name
        if not p.is_file() or p.is_symlink() or hashlib.sha256(p.read_bytes()).hexdigest() != value:
            raise ValueError('native LK source pin differs: ' + name)
    header = (source / 'target/evb6890v1_64_cpe_emmc/include/boot_part.h').read_bytes()
    runpy.run_path(str(BASE / 'check-lk-root-handoff.py'))['header_check'](header, contract)
    results = []
    for revision, name in [(2, 'platform/mediatek/common/bootctrl/2/bootctrl_api.c'),
                           (3, 'platform/mediatek/common/bootctrl/3/bootctrl.c')]:
        native = routine((source / name).read_text())
        mutants = [native, native.replace('EMMC_KCMDLINE_ROOT_B', 'EMMC_KCMDLINE_ROOT_A'),
                   native.replace('kcmdline_subst(EMMC_KCMDLINE_ROOT,', 'kcmdline_subst("missing-root-seed",')]
        if len(set(mutants)) != 3:
            raise ValueError('native LK mutation context differs')
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'boot_part.h').write_bytes(header)
            for index, body in enumerate(mutants):
                p, exe = Path(tmp) / 'native.c', Path(tmp) / 'native'
                p.write_text('#include "boot_part.h"\n' + model.replace('@@NATIVE@@', body))
                subprocess.run(['cc', '-std=c11', '-Wall', '-Werror',
                    *(['-fsanitize=address,undefined'] if sanitize else []), str(p), '-o', str(exe)], check=True)
                result = subprocess.run([str(exe)], capture_output=True, text=True)
                if index == 0:
                    if result.returncode:
                        raise ValueError(result.stderr)
                    print('LK common boot-control', revision, result.stdout.strip())
                elif result.returncode == 0:
                    raise ValueError('unsafe LK root mutation admitted')
        results.append(revision)
    return {'version': 1, 'native-bootctrl-versions': results, 'cases': 32,
        'mutations-refused': 4, 'sanitizers': sanitize,
        'source-derived-slot-hook-qualified': True,
        'modeled-boundaries': ['slot suffix', 'storage trap', 'queued kcmdline operations'],
        'native-kcmdline-finalization-executed': False, 'security-verification-executed': False,
        'matching-live-lk-binary-proven': False, 'firmware-admitted': False, 'hardware-qualified': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ['source', 'lock', 'contract', 'model', 'out']:
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--no-sanitize', action='store_true')
    a = p.parse_args()
    if a.out.exists(): raise ValueError('preserve existing LK source evidence')
    result = check(a.source, json.loads(a.lock.read_text()), json.loads(a.contract.read_text()),
                   a.model.read_text(), not a.no_sanitize)
    a.out.write_text(json.dumps(result,indent=2)+'\n')
