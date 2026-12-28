#!/usr/bin/env python3
"""Compare compiler diagnostics without hiding paths, messages or repeated warnings."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path, PurePosixPath
import re

LOCATION = re.compile(r'^(.*?):\d+(?::\d+)?: warning: (.+)$')
ANSI = re.compile(r'\x1b\[[0-9;]*m')
PREFIXES = ('/work/source/linux/', '/work/source/linux-6.12.112/', '../linux/')


def fingerprint(path, message):
    return hashlib.sha256((path+'\0'+message).encode()).hexdigest()


def parse(log):
    counts, records = Counter(), {}
    for number, line in enumerate(log.splitlines(), 1):
        line = ANSI.sub('', line)
        if not re.search(r'(^|\s)warning:', line): continue
        match = LOCATION.fullmatch(line)
        if not match: raise ValueError(f'unclassified warning format at log line {number}')
        path, message = match.groups()
        for prefix in PREFIXES:
            if path.startswith(prefix): path = path[len(prefix):]; break
        parts = PurePosixPath(path)
        if parts.is_absolute() or '..' in parts.parts or str(parts) != path:
            raise ValueError(f'warning source is outside known source roots at line {number}')
        ident = fingerprint(path, message)
        counts[ident] += 1
        records[ident] = {'path': path, 'message': message}
    return counts, records


def compare(log, baseline, profile):
    if baseline.get('schema') != 1: raise ValueError('unknown warning baseline schema')
    expected = Counter(baseline['profiles'][profile]['counts'])
    records = baseline['warnings']
    for ident, count in expected.items():
        row = records[ident]
        if fingerprint(row['path'], row['message']) != ident or type(count) is not int or count <= 0:
            raise ValueError('invalid warning baseline identity/count')
    actual, seen = parse(log)
    added, removed = actual-expected, expected-actual
    describe = lambda values: [dict(seen.get(ident, records.get(ident)), count=count)
                               for ident, count in sorted(values.items())]
    return {'schema': 1, 'profile': profile, 'observed-warning-count': sum(actual.values()),
            'observed-signature-count': len(actual), 'new-or-increased': describe(added),
            'removed-or-decreased': describe(removed), 'passed': not added,
            'scope': 'compiler diagnostics only; inherited warnings are not correctness acceptance'}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ('log', 'baseline', 'output'): p.add_argument('--'+arg, type=Path, required=True)
    p.add_argument('--profile', required=True)
    a = p.parse_args()
    if a.output.exists(): raise ValueError('output already exists')
    raw = a.baseline.read_bytes()
    result = compare(a.log.read_text(), json.loads(raw), a.profile)
    result['baseline-sha256'] = hashlib.sha256(raw).hexdigest()
    a.output.write_text(json.dumps(result, indent=2)+'\n')
    print(f"{result['observed-warning-count']} warnings, {len(result['new-or-increased'])} new/increased signatures")
    raise SystemExit(0 if result['passed'] else 1)
