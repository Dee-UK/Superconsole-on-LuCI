#!/usr/bin/env python3
"""Fail on Kconfig diagnostics from `make defconfig`, except exact known upstream cycles.

A recursive-dependency block is accepted only if its symbol set equals an entry in
known-upstream-diagnostics.json and none of those symbols is selected in the final
.config. Any other `error:` line is fatal. `WARNING:` lines are reported, not fatal.
"""
import argparse
import json
import re
import sys
from pathlib import Path

KNOWN = Path(__file__).resolve().parents[1] / 'known-upstream-diagnostics.json'


def parse(log):
    blocks, errors, warnings, cur = [], [], [], None
    for line in log.splitlines():
        if 'recursive dependency detected' in line:
            cur = set()
            blocks.append(cur)
            continue
        if cur is not None:
            m = re.search(r'symbol (\S+) (?:depends on|is selected by|is implied by) (\S+)', line)
            if m:
                cur.update(m.groups())
                continue
            if line.startswith('For a resolution') or line.startswith('subsection'):
                continue
            cur = None
        if re.search(r'\berror\b', line, re.I):
            errors.append(line)
        elif line.startswith('WARNING'):
            warnings.append(line)
    return blocks, errors, warnings


def check(log, config, known=KNOWN):
    allowed = [set(e['symbols']) for e in json.loads(Path(known).read_text())['recursive_dependency_cycles']]
    selected = {m[1] for m in re.finditer(r'^CONFIG_(\S+)=[ym]$', config, re.M)}
    blocks, errors, warnings = parse(log)
    findings = list(errors)
    for b in blocks:
        if not b:
            findings.append('recursive dependency block without symbols')
        elif b not in allowed:
            findings.append('unknown recursive dependency: ' + ' '.join(sorted(b)))
        elif b & selected:
            findings.append('known cycle involves selected symbols: ' + ' '.join(sorted(b & selected)))
    return {'accepted_cycles': [sorted(b) for b in blocks if b in allowed and not b & selected],
            'warnings': warnings, 'findings': findings}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('log', type=Path)
    p.add_argument('config', type=Path)
    a = p.parse_args()
    r = check(a.log.read_text(errors='replace'), a.config.read_text())
    print(json.dumps(r, indent=2))
    sys.exit(1 if r['findings'] else 0)
