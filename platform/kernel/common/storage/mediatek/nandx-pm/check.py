#!/usr/bin/env python3
"""Exercise actual checked NAND acquisition and callers; never access media."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess
import tempfile

BASE = Path(__file__).resolve().parent
PREP = runpy.run_path(str(BASE/'prepare.py'))


def check(reference=None, sanitize=True):
    source = PREP['transform'](reference.read_bytes()).decode() if reference else (BASE/'native.inc').read_text()
    names = ['nandx_get_device', 'nand_read', 'nand_write', 'nand_sync']
    actual = '\n'.join(PREP['function'](source, n) for n in names+['nandx_get_oob_device'])
    if reference:
        owned = (BASE/'native.inc').read_text()
        if any(PREP['function'](source, n) != PREP['function'](owned, n) for n in names+['nandx_get_oob_device']):
            raise ValueError('prepared NAND source differs from exercised bodies')
        actual += '\n'+PREP['function'](source, 'nand_write_oob')
    variants = [('actual', actual), ('unsafe-get', actual.replace('if (ret < 0)\n\t\treturn ret;', 'if (0)\n\t\treturn ret;', 1))]
    cases = 117 if reference else 69
    if reference:
        variants.append(('unsafe-queue-return', actual.replace('goto write_oob_end;', 'return ret;', 1).replace('\nwrite_oob_end:', '')))
        old = reference.read_text()
        variants.append(('original-unchecked', '\n'.join(PREP['function'](old, n) for n in names)))
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        for name, routines in variants:
            path = root/(name+'.c'); exe = root/name
            path.write_text((BASE/'model.c').read_text().replace('/* NATIVE */', routines))
            build = subprocess.run(['cc', '-O1', '-Wall', '-Wextra', '-Werror',
                                    *(['-DORIGINAL_SOURCE'] if name == 'original-unchecked' else []),
                                    *(['-DFULL_OOB_SOURCE'] if reference and name != 'original-unchecked' else []),
                                    *(['-fsanitize=address,undefined'] if sanitize else []), str(path), '-o', str(exe)], capture_output=True, text=True, timeout=30)
            if build.returncode: raise ValueError('NAND PM model compilation failed: '+build.stderr)
            result = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
            if name == 'actual':
                if result.returncode or f'PASS {cases} actual NAND PM/IO/buffer cases' not in result.stdout:
                    raise ValueError('NAND PM model failed: '+result.stderr)
            elif not result.returncode: raise ValueError('unchecked PM acquisition was admitted')
    return {'version': 1, 'actual-body-cases': cases, 'unsafe-acquisition-rejected': True,
            'OOB-queue-leaked-reference-rejected': reference is not None,
            'original-unchecked-source-rejected': reference is not None,
            'complete-private-source-prepared': reference is not None, 'sanitizers': sanitize,
            'PM-locking-and-controller-boundaries': 'modeled', 'hardware-accessed': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--reference', type=Path)
    p.add_argument('--no-sanitize', action='store_true'); p.add_argument('--out', type=Path); a = p.parse_args()
    result = check(a.reference, not a.no_sanitize)
    if a.out:
        if a.out.exists(): raise ValueError('preserve prior NAND PM evidence')
        a.out.write_text(json.dumps(result, indent=2)+'\n')
    print(f"PASS {result['actual-body-cases']} actual NAND power/IO/buffer cases and unsafe controls")
