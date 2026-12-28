#!/usr/bin/env python3
"""Admit one kernel cohort release into the common distribution (ADR-0015).

Reads a Codex release directory and checks it against kernel-contract/: every file
listed in SHA256SUMS verifies, release and vermagic agree, the module archive holds
exactly the declared modules (hash, safe path, root ownership), Module.symvers is the
declared one, and kernel.config provides every required option of the selected
distribution features. Prints a JSON report. Exit 1 on any finding. Read-only.
"""
import argparse
import hashlib
import json
import re
import sys
import tarfile
from pathlib import Path

REQUIRED = ['SHA256SUMS', 'Image.gz', 'kernel.config', 'kernel.release', 'Module.symvers',
            'modules.builtin', 'modules.builtin.modinfo', 'modules.order', 'module-cohort.json', 'modules.tar.gz']
CONTRACT = Path(__file__).resolve().parents[1] / 'kernel-contract' / 'required-features.json'


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def config_values(text):
    values = {}
    for line in text.splitlines():
        m = re.fullmatch(r'CONFIG_([A-Za-z0-9_]+)=(.*)', line)
        if m:
            values[m[1]] = m[2]
        m = re.fullmatch(r'# CONFIG_([A-Za-z0-9_]+) is not set', line)
        if m:
            values[m[1]] = 'n'
    return values


def check(release, features, contract=CONTRACT, require_dtb=False):
    findings, report = [], {'release_dir': str(release)}
    missing = [n for n in REQUIRED if not (release / n).is_file()]
    if missing:
        return {**report, 'findings': [f'missing required file: {n}' for n in missing]}

    sums = {}
    for line in (release / 'SHA256SUMS').read_text().splitlines():
        if line.strip():
            digest, name = line.split(None, 1)
            sums[name.lstrip('*')] = digest
    for name in REQUIRED[1:]:
        if name not in sums:
            findings.append(f'{name} not listed in SHA256SUMS')
    for name, digest in sorted(sums.items()):
        p = release / name
        if '/' in name or name.startswith('.'):
            findings.append(f'SHA256SUMS lists unsafe entry {name}')
        elif not p.is_file():
            report.setdefault('notes', []).append(f'{name} listed but not present')
        elif sha(p) != digest:
            findings.append(f'{name}: hash mismatch')

    kr = (release / 'kernel.release').read_text().strip()
    cohort = json.loads((release / 'module-cohort.json').read_text())
    if cohort.get('kernel_release') != kr:
        findings.append(f'cohort kernel_release {cohort.get("kernel_release")} != kernel.release {kr}')
    if cohort.get('symvers_sha256') != sha(release / 'Module.symvers'):
        findings.append('Module.symvers is not the cohort symvers')
    modules = {m['path']: m for m in cohort.get('modules', [])}
    if len(modules) != cohort.get('module_count', -1):
        findings.append('module_count does not match module list')
    for path, m in modules.items():
        if not str(m.get('vermagic', '')).startswith(kr + ' '):
            findings.append(f'{path}: vermagic {m.get("vermagic")!r} is not for {kr}')

    seen = {}
    with tarfile.open(release / 'modules.tar.gz') as tar:
        for member in tar:
            name = member.name[2:] if member.name.startswith('./') else member.name
            if member.isdir() and name in ('', '.'):
                continue
            if name.startswith('/') or '..' in Path(name).parts or not member.isfile():
                findings.append(f'unsafe or non-file archive member {member.name}')
                continue
            if member.uid or member.gid:
                findings.append(f'{name}: owner {member.uid}:{member.gid}, not root')
            seen[name] = hashlib.sha256(tar.extractfile(member).read()).hexdigest()
    for path in sorted(set(modules) | set(seen)):
        if path not in seen:
            findings.append(f'{path}: declared but not in modules.tar.gz')
        elif path not in modules:
            findings.append(f'{path}: in modules.tar.gz but not declared')
        elif modules[path].get('sha256') != seen[path]:
            findings.append(f'{path}: archive hash differs from cohort')
    order = [l.strip() for l in (release / 'modules.order').read_text().splitlines() if l.strip()]
    if sorted(p[:-3] + '.o' for p in modules) != sorted(order):
        findings.append('modules.order does not match the declared modules')

    config = config_values((release / 'kernel.config').read_text())
    wanted = json.loads(Path(contract).read_text())['features']
    names = {Path(p).name[:-3].replace('-', '_') for p in modules}
    feature_report = {}
    for feature in features:
        if feature not in wanted:
            findings.append(f'unknown distribution feature {feature}')
            continue
        rows = {}
        for symbol, allowed in sorted(wanted[feature].items()):
            got = config.get(symbol, 'absent')
            ok = got == 'y' or (allowed == 'ym' and got == 'm')
            rows[symbol] = got
            if not ok:
                findings.append(f'feature {feature}: CONFIG_{symbol}={got}, needs {"y" if allowed == "y" else "y or m"}')
        feature_report[feature] = rows

    dtbs = sorted(p.name for p in release.glob('*.dtb'))
    if not dtbs:
        (findings if require_dtb else report.setdefault('notes', [])).append('no DTB artifact (KR-02)')
    initramfs = config.get('INITRAMFS_SOURCE', '""')
    report.update({
        'kernel_release': kr,
        'image_sha256': sums.get('Image.gz'),
        'config_sha256': sums.get('kernel.config'),
        'symvers_sha256': cohort.get('symvers_sha256'),
        'module_count': len(modules),
        'module_names': sorted(names),
        'embedded_initramfs': initramfs != '""',
        'dtbs': dtbs,
        'features': feature_report,
        'findings': findings,
    })
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('release', type=Path)
    p.add_argument('--features', default='base,router,storage-nand-ubi,wifi-mt76')
    p.add_argument('--require-dtb', action='store_true')
    a = p.parse_args()
    r = check(a.release, [f for f in a.features.split(',') if f], require_dtb=a.require_dtb)
    print(json.dumps(r, indent=2, sort_keys=True))
    sys.exit(1 if r['findings'] else 0)
