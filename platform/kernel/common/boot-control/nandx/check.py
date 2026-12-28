#!/usr/bin/env python3
"""Exercise the actual owned NAND preflight body with faulting read boundaries."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

BASE = Path(__file__).resolve().parent


def check(sanitize=True):
    source = (BASE/'preflight.inc').read_text().replace('#include "lk-ab0-nandx.h"', '')
    variants = [('actual', source),
                ('unsafe-corrected-ECC', source.replace('if (ret)\n\t\treturn ret < 0 ? ret : -EUCLEAN;', 'if (ret < 0)\n\t\treturn ret;', 1)),
                ('unsafe-FDM', source.replace('if (memchr_inv(oob, 0xff, sizeof(oob)))', 'if (0 && memchr_inv(oob, 0xff, sizeof(oob)))')),
                ('unsafe-physical-empty', source.replace('ret = e5_safe_erased_row(chip, offset / 4096 + page, scratch);', 'ret = 0;'))]
    cases = None
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for name, body in variants:
            c = root/(name+'.c'); exe = root/name
            c.write_text((BASE/'model.c').read_text().replace('/* NATIVE */', body))
            build = subprocess.run(['cc', '-O1', '-Wall', '-Wextra', '-Werror',
                            *(['-fsanitize=address,undefined'] if sanitize else []), str(c), '-o', str(exe)],
                           capture_output=True, text=True, timeout=30)
            if build.returncode: raise ValueError('preflight model compilation failed: '+build.stderr)
            result = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
            marker = re.search(r'^PASS NANDX_AB0_PREFLIGHT (\d+) cases;', result.stdout, re.M)
            if name == 'actual':
                if result.returncode or not marker: raise ValueError('native-body preflight model failed: '+result.stderr)
                cases = int(marker[1])
            elif not result.returncode: raise ValueError('unsafe NAND preflight admitted: '+name)
    return {'version': 1, 'actual-body-cases': cases, 'unsafe-controls-rejected': len(variants)-1,
            'source-sha256': {n: hashlib.sha256((BASE/n).read_bytes()).hexdigest() for n in ['preflight.inc', 'preflight.h', 'model.c']},
            'sanitizers': sanitize, 'read-and-raw-controller-boundaries': 'modeled',
            'native-object-compiled': False, 'native-transport-writer-implemented': False,
            'DT-or-cohort-activated': False, 'hardware-accessed': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--no-sanitize', action='store_true')
    p.add_argument('--out', type=Path); a = p.parse_args(); result = check(not a.no_sanitize)
    if a.out:
        if a.out.exists(): raise ValueError('preserve prior NAND preflight evidence')
        a.out.write_text(json.dumps(result, indent=2)+'\n')
    print(f"PASS {result['actual-body-cases']} actual NAND preflight cases and {result['unsafe-controls-rejected']} unsafe controls")
