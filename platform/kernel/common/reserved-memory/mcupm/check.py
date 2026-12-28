#!/usr/bin/env python3
"""Exercise owned MCUPM layout and, with private input, actual driver callers."""
import argparse
import json
from pathlib import Path
import re
import runpy
import subprocess
import tempfile

BASE = Path(__file__).resolve().parent
API = runpy.run_path(str(BASE / 'prepare.py'))


def execute(root, label, code, module=False, sanitize=True):
    source, binary = root / (label + '.c'), root / label
    source.write_text(code)
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
        '-Wno-unused-parameter', '-Wno-misleading-indentation',
        *(['-fsanitize=address,undefined'] if sanitize else []),
        *(['-DMODULE=1'] if module else []), str(source), '-o', str(binary)], check=True)
    return subprocess.run([str(binary)], capture_output=True, text=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', type=Path)
    parser.add_argument('--no-sanitize', action='store_true')
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.out and args.out.exists():raise ValueError('MCUPM model receipt exists')
    helper = (BASE / 'layout.inc').read_text()
    template = (BASE / 'layout-model.c').read_text()
    after = None
    if args.reference:after = API['prepared'](args.reference.read_bytes()).decode()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for i, text in enumerate([helper, helper.replace('used > size', '0', 1),
                helper.replace('check_add_overflow(base, size - 1, &end)', '0', 1)]):
            result = execute(root, 'layout' + str(i), template.replace('@@LAYOUT@@', text), sanitize=not args.no_sanitize)
            if i:
                if result.returncode == 0:raise ValueError('MCUPM region/layout mutation admitted')
            else:
                if result.returncode:raise ValueError(result.stderr)
                print(result.stdout.strip())
                count = int(re.search(r'PASS (\d+) actual MCUPM layout', result.stdout)[1])
        if after is not None:
            functions = '\n'.join(API['function'](after, name) for name in [
                'mcupm_assign_memory_block', 'mcupm_map_memory_region',
                'mcupm_reserve_mem_of_init', 'mcupm_reserve_memory_init', 'mcupm_device_probe'])
            native = (BASE / 'native-model.c').read_text().replace('@@LAYOUT@@', helper)
            for mode in (False, True):
                for i, text in enumerate([functions,
                        functions.replace('of_node_put(rmem_node);', '', 1),
                        functions.replace('mcupm_reserve_mblock[id].start_virt = 0;',
                                          'mcupm_reserve_mblock[id].start_virt = 1;', 1)]):
                    result = execute(root, 'native' + str(int(mode)) + str(i),
                        native.replace('@@FUNCTIONS@@', text), mode, not args.no_sanitize)
                    if i:
                        if result.returncode == 0:raise ValueError('MCUPM OF-reference/early-virtual mutation admitted')
                    else:
                        if result.returncode:raise ValueError(result.stderr)
                        print(result.stdout.strip())
    report = {'version': 1, 'status': 'MCUPM_LAYOUT_BOUNDARY_PASS',
        'layout-helper-sha256': API['sha'](helper.encode()), 'layout-boundary-cases': count,
        'region-overflow-and-layout-bound-mutations-rejected': True,
        'actual-driver-callers-tested': after is not None,
        'actual-module-and-built-in-modes': after is not None,
        'OF-reference-and-early-virtual-mutations-rejected': after is not None,
        'source-before-sha256': API['sha'](args.reference.read_bytes()) if after else None,
        'source-after-sha256': API['sha'](after.encode()) if after else None,
        'sanitizers': not args.no_sanitize, 'kernel-mapping-and-PM-boundaries-simulated': True,
        'native-compiler-qualified': False, 'hardware-qualified': False}
    if args.out:args.out.write_text(json.dumps(report, indent=2) + '\n')
    print('PASS MCUPM mutation controls; actual private-source caller models:', after is not None)


if __name__ == '__main__':main()
