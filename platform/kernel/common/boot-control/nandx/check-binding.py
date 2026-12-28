#!/usr/bin/env python3
"""Exercise actual native binding identity, acquisition failures and teardown order."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

BASE = Path(__file__).resolve().parent


def check(sanitize=True):
    body = re.sub(r'^#include .+\n', '', (BASE/'binding.inc').read_text(), flags=re.M)
    variants = [('actual', body),
                ('unsafe-writable-master', body.replace('(master->flags & MTD_WRITEABLE)', '0')),
                ('unsafe-foreign-master', body.replace('mtd_get_master(partition) != master', '0')),
                ('unsafe-resource-leak', body.replace('devres_release_group(dev, &nandx_ab0_group_id);', '(void)dev;'))]
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for name, source in variants:
            c = root/(name+'.c'); exe = root/name
            c.write_text((BASE/'binding-model.c').read_text().replace('/* BINDING */', source))
            built = subprocess.run(['cc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror',
                                    '-I', str(BASE.parent), *(['-fsanitize=address,undefined'] if sanitize else []),
                                    str(c), str(BASE.parent/'lk-ab0.c'), '-o', str(exe)],
                                   capture_output=True, text=True, timeout=30)
            if built.returncode:
                raise ValueError('binding fixture compilation: '+built.stderr)
            ran = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
            if name == 'actual':
                match = re.search(r'^PASS NANDX_BINDING (\d+) cases;', ran.stdout, re.M)
                if ran.returncode or not match:
                    raise ValueError('actual native binding failed: '+ran.stderr)
                cases = int(match[1])
            elif not ran.returncode:
                raise ValueError('unsafe binding admitted: '+name)
    return {'version': 1, 'actual-binding-cases': cases, 'unsafe-controls-rejected': len(variants)-1,
            'sanitizers': sanitize, 'source-sha256': {n: hashlib.sha256((BASE/n).read_bytes()).hexdigest()
                                                    for n in ['binding.inc', 'binding-model.c']},
            'scope': 'Actual binding helpers; OF properties/references, MTD identity and devres are modeled boundaries',
            'native-Linux-registration-runtime-qualified': False, 'hardware-accessed': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--no-sanitize', action='store_true'); p.add_argument('--out', type=Path)
    a = p.parse_args(); result = check(not a.no_sanitize)
    if a.out:
        if a.out.exists(): raise ValueError('preserve binding evidence')
        a.out.write_text(json.dumps(result, indent=2)+'\n')
    print(f"PASS {result['actual-binding-cases']} actual binding cases and {result['unsafe-controls-rejected']} controls")
