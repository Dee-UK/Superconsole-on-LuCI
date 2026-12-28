#!/usr/bin/env python3
"""Retain all successful unittest evidence except its nondeterministic elapsed time."""
import argparse
import json
from pathlib import Path
import re


def canonicalize(text,raw_receipt='retained native workspace input'):
    if not text.endswith('\nOK\n') or 'Traceback (most recent call last)' in text:
        raise ValueError('complete successful unskipped unittest receipt required')
    pattern = re.compile(r'^(Ran ([1-9][0-9]*) tests?) in [0-9]+\.[0-9]+s$', re.M)
    matches = list(pattern.finditer(text))
    if len(matches) != 1:
        raise ValueError('one positive native unittest summary required')
    count = int(matches[0].group(2))
    result = pattern.sub(lambda match: match.group(1) + ' (elapsed time excluded from artifact identity)', text)
    return result, {'version': 1, 'test-framework': 'unittest', 'tests': count,
                    'status': 'success', 'normalization': 'Only the one summary elapsed-time field; all other text retained',
                    'raw-receipt': raw_receipt,
                    'hardware-qualified': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('input', 'output', 'policy'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.policy.exists():
        raise ValueError('canonical receipt output already exists')
    result, policy = canonicalize(args.input.read_text(),args.input.name)
    args.output.write_text(result)
    args.policy.write_text(json.dumps(policy, indent=2) + '\n')
