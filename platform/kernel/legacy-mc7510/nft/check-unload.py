#!/usr/bin/env python3
"""Exercise the actual exit body against pending/running destruction scenarios."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess
import tempfile

BASE = Path(__file__).resolve().parent
SOURCE = runpy.run_path(str(BASE/'prepare-lifetime.py'))
BODY = runpy.run_path(str(BASE/'check-set-lifecycle.py'))['body']


def check(path, sanitize=True):
    before = path.read_bytes(); after = SOURCE['corrected'](before)
    harness = (BASE/'unload-model.c').read_text()
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        for name, raw in [('qualified-before', before), ('corrected', after)]:
            text = raw.decode().replace('static void __exit nf_tables_module_exit(', 'static void nf_tables_module_exit(')
            start, end = BODY(text, 'nf_tables_module_exit')
            source = root/(name+'.c'); exe = root/name
            source.write_text(harness.replace('/* EXIT_BODY */', text[start:end]))
            flags = ['-fsanitize=address,undefined'] if sanitize else []
            built = subprocess.run(['cc', '-O1', '-Wall', '-Wextra', '-Werror', *flags,
                                    str(source), '-o', str(exe)], capture_output=True, text=True, timeout=30)
            if built.returncode: raise ValueError('exit-body model compilation failed: '+built.stderr)
            result = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
            if name == 'corrected':
                if result.returncode or result.stdout != 'PASS 12 actual exit-body cases; modeled workqueue semantics only\n':
                    raise ValueError('corrected unload model failed: '+result.stdout+result.stderr)
            elif not result.returncode or '!objects' not in result.stderr:
                raise ValueError('original pending-work leak was not reproduced')
    return {'version': 1, 'actual-source-exit-body-exercised': True, 'corrected-cases': 12,
            'original-pending-work-leak-reproduced': True, 'sanitizers': 'ASan/UBSan' if sanitize else False,
            'before-sha256': SOURCE['sha'](before), 'after-sha256': SOURCE['sha'](after),
            'workqueue-RCU-and-allocation-boundaries': 'modeled; no Linux concurrency claim',
            'hardware-accessed': False, 'new-module-admission': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--source', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True); p.add_argument('--no-sanitize', action='store_true'); a = p.parse_args()
    if a.out.exists(): raise ValueError('preserve prior unload evidence')
    a.out.write_text(json.dumps(check(a.source, not a.no_sanitize), indent=2)+'\n')
    print('PASS actual exit-body12 cases; original pending-work leak reproduced; modeled workqueue only')
