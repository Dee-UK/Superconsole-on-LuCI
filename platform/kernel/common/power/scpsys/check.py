#!/usr/bin/env python3
"""Exercise private native scpsys routines without changing power sequencing."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

BASE = Path(__file__).resolve().parent


def function(text, name):
    start = text.index('static int ' + name + '(')
    brace = text.index('{', start)
    depth = 1
    end = brace + 1
    while depth:
        depth += (text[end] == '{') - (text[end] == '}')
        end += 1
    return text[start:end]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--no-sanitize', action='store_true')
    args = parser.parse_args()
    if args.out.exists():
        raise ValueError('existing scpsys evidence must be preserved')
    lock = json.loads((BASE / 'source.lock.json').read_text())
    raw = args.reference.read_bytes()
    if hashlib.sha256(raw).hexdigest() != lock['sha256']:
        raise ValueError('unexpected native scpsys source')
    routines = '\n'.join(function(raw.decode(), n) for n in
        ['scpsys_pwr_con_is_on', 'scpsys_domain_is_on', 'scpsys_power_on'])
    template = (BASE / 'native-model.c').read_text()
    mutants = [routines,
        routines.replace('if (ret < 0)\n\t\tgoto err_pwr_ack;',
                         'if (0)\n\t\tgoto err_pwr_ack;', 1),
        routines.replace('return ret;\n}', 'return 0;\n}', 1)]
    if len(set(mutants)) != 3:
        raise ValueError('native mutation context differs')
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for index, source in enumerate(mutants):
            path, binary = root / f'model{index}.c', root / f'model{index}'
            path.write_text(template.replace('@@NATIVE@@', source))
            subprocess.run(['cc', '-std=gnu11', '-Wall', '-Wextra', '-Werror',
                *([] if args.no_sanitize else ['-fsanitize=address,undefined']),
                str(path), '-o', str(binary)], check=True)
            result = subprocess.run([str(binary)], capture_output=True, text=True)
            if index == 0:
                if result.returncode:
                    raise ValueError(result.stderr)
                print(result.stdout.strip())
            elif result.returncode == 0:
                raise ValueError('unsafe scpsys mutation admitted')
    report = {'version': 1, 'status': 'SCPSYS_NATIVE_ERROR_PATH_PASS',
        'native-source-sha256': lock['sha256'], 'cases': 15,
        'missing-ack-and-false-success-mutations-rejected': True,
        'sanitizers': not args.no_sanitize,
        'boundaries-modeled': ['MMIO', 'poll duration', 'regulator', 'clock', 'SRAM', 'bus protection'],
        'power-sequencing-changed': False, 'hardware-qualified': False}
    with args.out.open('x') as out:
        json.dump(report, out, indent=2)
        out.write('\n')
    print('PASS native scpsys error propagation and mutation controls')


if __name__ == '__main__':
    main()
