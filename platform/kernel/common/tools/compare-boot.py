#!/usr/bin/env python3
"""Compare private kernel/UART captures offline. Reports remain private evidence.

This is an incident inventory, not a hardware acceptance or automatic waiver.
Each Linux banner starts a new boot; repeated UART boots are compared separately.
Only presentation differences are normalized. Error codes, MMIO values, domain
names, reserve counts and warning multiplicity remain significant.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

KERNEL = re.compile(r'^\[\s*(\d+\.\d+)\]\s*(.*)')
INCIDENT = re.compile(
    r'\b(warn(?:ing)?|fail(?:ed|ure)?|error|invalid|unsupported|unavailable|'
    r'unable|timeout|oops|bug)\b|returned -\d+|not found|cannot |can.t |'
    r'no trip|no .*?(?:irq|clock)|dummy regulator|not a multiple', re.I)
BOOTSTRAP = re.compile(r'^(?:mount: .*failed:|Kernel UBI bootstrap failed:)')
ANSI = re.compile(r'\x1b\[[0-9;]*[A-Za-z]')


def signature(message):
    message = ANSI.sub('', message)
    # Strip instruction addresses/offsets, not arbitrary register/error values.
    message = re.sub(r'\+0x[0-9a-f]+/0x[0-9a-f]+', '+<offset>/<size>', message)
    message = re.sub(r'CPU: \d+ PID: \d+', 'CPU: <cpu> PID: <pid>', message)
    message = re.sub(r'after \d+ usecs', 'after <duration> usecs', message)
    return message


def capture(raw):
    boots = []
    for line_number, line in enumerate(raw.decode(errors='replace').splitlines(), 1):
        match = KERNEL.match(ANSI.sub('', line))
        if match:
            timestamp, message = float(match[1]), match[2]
            if message.startswith('Linux version '):
                boots.append({'banner': message, 'banner-line': line_number,
                              'last-kernel-time': timestamp, 'incidents': [],
                              'kernel-records': 0})
            if not boots:
                continue  # Require a banner: an incomplete capture is not a boot.
            boot = boots[-1]
            boot['kernel-records'] += 1
            boot['last-kernel-time'] = max(boot['last-kernel-time'], timestamp)
            # Successful initcall names and success-valued diagnostics aren't faults.
            if re.search(r'^(?:calling |initcall .* returned 0\b)', message):
                continue
            if re.search(r'\berror=0(?:\s|$)', message):
                continue
            if not INCIDENT.search(message):
                continue
            kind = 'kernel'
        elif boots and BOOTSTRAP.match(line):
            message, timestamp, kind = line, None, 'bootstrap'
        else:
            continue
        boots[-1]['incidents'].append({'line': line_number, 'time': timestamp,
                                      'kind': kind, 'signature': signature(message)})
    if not boots:
        raise ValueError('capture has no Linux banner; boot comparison is unavailable')
    return boots


def compare(reference, candidate):
    refs, boots = capture(reference), capture(candidate)
    # A reference may itself contain multiple reboots. Never sum their counts.
    allowance = Counter()
    for boot in refs:
        allowance |= Counter((i['kind'], i['signature']) for i in boot['incidents'])
    for boot in boots:
        counts = Counter((i['kind'], i['signature']) for i in boot['incidents'])
        added = counts - allowance
        boot['new-or-increased'] = [
            {'kind': kind, 'signature': text, 'extra-count': count}
            for (kind, text), count in sorted(added.items())]
        boot['inherited-incident-count'] = sum((counts & allowance).values())
        # Later reference failures have no comparable observation in a short boot.
        boot['reference-later-observations-not-qualified'] = any(
            r['last-kernel-time'] > boot['last-kernel-time'] for r in refs)
    return {'version': 1, 'scope': 'offline incident inventory; manual review required',
            'reference-sha256': hashlib.sha256(reference).hexdigest(),
            'candidate-sha256': hashlib.sha256(candidate).hexdigest(),
            'reference-boot-count': len(refs), 'candidate-boot-count': len(boots),
            'candidate-boots': boots, 'hardware-qualified': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--candidate', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True,
                        help='new PRIVATE report path; may contain unit identifiers')
    parser.add_argument('--fail-on-new', action='store_true')
    args = parser.parse_args()
    report = compare(args.reference.read_bytes(), args.candidate.read_bytes())
    # Exclusive creation: never overwrite a preserved trial or earlier receipt.
    with args.output.open('x') as out:
        json.dump(report, out, indent=2)
        out.write('\n')
    counts = [sum(x['extra-count'] for x in b['new-or-increased'])
              for b in report['candidate-boots']]
    print('Boots:', len(counts), '; new/increased incidents per boot:', counts)
    if args.fail_on_new and any(counts):
        raise SystemExit(2)


if __name__ == '__main__':
    main()
