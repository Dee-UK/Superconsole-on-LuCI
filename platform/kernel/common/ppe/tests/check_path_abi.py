#!/usr/bin/env python3
"""Compile exact before/after path declarations and prove guard sensitivity."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess
import tempfile

BASE = Path(__file__).resolve().parents[1]
m = runpy.run_path(str(BASE/'compat/prepare-path-abi.py'))
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--tree', type=Path, required=True)
p.add_argument('--baseline', type=Path, required=True)
a = p.parse_args()
actual = m['declaration']((a.tree/m['NAME']).read_text())
previous = a.baseline.read_text()
guard = (BASE/'compat/path-abi-compile.c').read_text()
guard = '\n'.join(line for line in guard.splitlines() if not line.startswith('#include'))
preamble = '''#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#define ETH_ALEN 6
#ifndef __used
#define __used __attribute__((used))
#endif
#define static_assert(...) _Static_assert(__VA_ARGS__, "native PPE path ABI")
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint16_t __be16;
'''
main = '''
int main(void) {
 printf("{\\\"path-size\\\":%u,\\\"path-alignment\\\":%u,\\\"dev-offset\\\":%u,\\\"union-offset\\\":%u,\\\"mdma-size\\\":%u,\\\"mdma-enum\\\":%u}\\n",
 sc_ppe_path_abi_facts[0],sc_ppe_path_abi_facts[1],sc_ppe_path_abi_facts[2],
 sc_ppe_path_abi_facts[3],sc_ppe_path_abi_facts[4],sc_ppe_path_abi_facts[5]);return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    src, exe = Path(tmp)/'path.c', Path(tmp)/'path'
    src.write_text(preamble+previous+actual+guard+main)
    flags = ['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', str(src), '-o', str(exe)]
    subprocess.run(flags, check=True)
    facts = json.loads(subprocess.check_output([str(exe)]))
    # A hypothetical oversized member must fail the very same native guards.
    broken = actual.replace('u8 ppe_idx;', 'u8 ppe_idx; unsigned long invalid_expansion[8];')
    if broken == actual:
        raise ValueError('MDMA negative test context absent')
    src.write_text(preamble+previous+broken+guard+main)
    failed = subprocess.run(flags, capture_output=True)
    if failed.returncode == 0 or b'static assertion failed' not in failed.stderr:
        raise ValueError('ABI guard failed to reject union growth')
print(json.dumps({'version': 1, **facts, 'all-existing-layouts-and-values-identical': True,
                  'oversized-member-rejected': True, 'provider-enabled': False}, sort_keys=True))
