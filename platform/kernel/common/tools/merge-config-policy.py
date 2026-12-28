#!/usr/bin/env python3
"""Canonicalize ordered Kconfig fragments with explicitly named overrides."""
import argparse
from pathlib import Path
import re
import runpy

settings = runpy.run_path(str(Path(__file__).with_name('verify-config-transition.py')))['settings']

def merge(fragments, overrides=()):
    if any(not isinstance(key, str) or not re.fullmatch(r'CONFIG_\w+', key) for key in overrides):
        raise ValueError('invalid override symbol')
    result = {}
    for raw in fragments:
        for key, value in settings(raw).items():
            if key in result and result[key] != value and key not in overrides:
                raise ValueError('conflicting policy requires explicit override: ' + key)
            result[key] = value
    return ''.join(('# ' + key + ' is not set' if value == 'n' else key + '=' + value) + '\n'
                   for key, value in sorted(result.items())).encode()

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--allow-override', action='append', default=[])
    parser.add_argument('fragments', nargs='+', type=Path)
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        raise ValueError('policy output exists')
    raw = merge([p.read_bytes() for p in args.fragments], args.allow_override)
    args.output.write_bytes(raw)
