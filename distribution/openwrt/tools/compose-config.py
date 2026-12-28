#!/usr/bin/env python3
"""Compose explicit distribution selections and reject conflicts or defconfig losses."""
import argparse
from pathlib import Path
import re

SET = re.compile(r'(CONFIG_[A-Za-z0-9_+.-]+)=(y|m|n|[0-9]+|0x[0-9a-fA-F]+|"[^"\n]*")')
UNSET = re.compile(r'# (CONFIG_[A-Za-z0-9_+.-]+) is not set')


def selections(paths):
    result, origins = {}, {}
    for path in paths:
        for number, raw in enumerate(Path(path).read_text().splitlines(), 1):
            line = raw.strip()
            unset = UNSET.fullmatch(line)
            if unset:
                key, value = unset[1], 'n'
            elif not line or line.startswith('#'):
                continue
            else:
                match = SET.fullmatch(line)
                if not match:
                    raise ValueError(f'{path}:{number}: invalid config assignment')
                key, value = match.groups()
            if key in result and result[key] != value:
                raise ValueError(f'{key}: conflicting selection at {origins[key]} and {path}:{number}')
            result[key] = value
            origins[key] = f'{path}:{number}'
    if not result:
        raise ValueError('empty configuration selection')
    return result


def render(values):
    return ''.join(f'# {key} is not set\n' if value == 'n' else f'{key}={value}\n'
                   for key, value in sorted(values.items()))


def check(required, actual):
    missing = [f'{key}: wanted {value}, got {actual.get(key, "absent")}'
               for key, value in sorted(required.items()) if actual.get(key) != value]
    if missing:
        raise ValueError('defconfig changed required selections:\n' + '\n'.join(missing))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('fragments', type=Path, nargs='+')
    p.add_argument('--output', type=Path)
    p.add_argument('--check', type=Path)
    a = p.parse_args()
    required = selections(a.fragments)
    if a.check:
        check(required, selections([a.check]))
        print(f'{len(required)} required selections retained')
    elif a.output:
        a.output.write_text(render(required))
    else:
        print(render(required), end='')
