#!/usr/bin/env python3
"""Reproducibility comparison of two distribution builds of one source (offline).

Compares the deterministic artifacts byte for byte (SHA256SUMS.unsigned of each release)
and, when they differ, the two extracted root filesystems file by file. Every remaining
difference is classified: a difference is accepted only when it is caused by OpenWrt's
per-build package-signing key: the image's /etc/apk/keys entry, and in the installed
database only the signature-dependent container fields of packages (S: size, C: identity,
Z: of the key file) and script entries whose content is identical once the identity
suffix is removed. Anything else is a reproducibility finding. content_identity hashes
every file except the key: equal identities mean identical installed content.

  compare-builds.py --a SUMS_A --b SUMS_B [--root-a DIR --root-b DIR] --output report.json
"""
import argparse
import hashlib
import io
import json
import re
import sys
import tarfile
from pathlib import Path

KEY_FILES = {'etc/apk/keys/public-key.pem'}
DB = 'lib/apk/db/installed'
SCRIPTS = 'lib/apk/db/scripts.tar.gz'


def sums(p):
    out = {}
    for line in Path(p).read_text().splitlines():
        h, name = line.split(None, 1)
        out[name.split('-squashfs-')[-1]] = h
    return out


def tree(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob('*')) if p.is_file() and not p.is_symlink()}


def owners(root):
    """Package name -> its installed-database record lines; file -> owning package."""
    recs, files, cur, d = {}, {}, None, None
    for line in (root / DB).read_text().splitlines():
        if line.startswith('P:'):
            cur = line[2:]
            recs[cur] = []
        if cur is None:
            continue
        recs[cur].append(line)
        if line.startswith('F:'):
            d = line[2:]
        elif line.startswith('R:'):
            files[f'{d}/{line[2:]}'] = cur
    return recs, files


def db_signature_only(ra, rb, key_files):
    """True when two installed-database records differ only in signature-dependent fields."""
    if len(ra) != len(rb):
        return False
    last_r = None
    for x, y in zip(ra, rb):
        if x.startswith('R:'):
            last_r = x[2:]
        if x == y:
            continue
        if x[:2] != y[:2] or x[:2] not in ('S:', 'C:', 'Z:'):
            return False
        if x[:2] == 'Z:' and last_r not in {f.rsplit('/', 1)[-1] for f in key_files}:
            return False
    return True


def scripts(root):
    with tarfile.open(root / SCRIPTS) as t:
        return {re.sub(r'\.X[0-9a-f]+\.', '.', m.name): t.extractfile(m).read() for m in t.getmembers() if m.isfile()}


def normal_db(root):
    """Installed database without the signature-dependent fields."""
    out, last_r = [], None
    for line in (root / DB).read_text().splitlines():
        if line.startswith('R:'):
            last_r = line[2:]
        if line[:2] in ('S:', 'C:') or (line[:2] == 'Z:' and last_r in {f.rsplit('/', 1)[-1] for f in KEY_FILES}):
            continue
        out.append(line)
    return '\n'.join(out).encode()


def content_identity(t, root):
    """Every installed file except the signing key; the package database and scripts in
    their signature-independent form."""
    h = hashlib.sha256()
    for k in sorted(t):
        if k in KEY_FILES:
            continue
        v = hashlib.sha256(normal_db(root)).hexdigest() if k == DB else \
            hashlib.sha256(json.dumps({n: hashlib.sha256(c).hexdigest() for n, c in sorted(scripts(root).items())}).encode()).hexdigest() \
            if k == SCRIPTS else t[k]
        h.update(f'{k}\0{v}\n'.encode())
    return h.hexdigest()


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('--a', type=Path, required=True)
    a.add_argument('--b', type=Path, required=True)
    a.add_argument('--root-a', type=Path)
    a.add_argument('--root-b', type=Path)
    a.add_argument('--output', type=Path, required=True)
    x = a.parse_args()
    sa, sb = sums(x.a), sums(x.b)
    artifacts = {k: {'a': sa.get(k), 'b': sb.get(k), 'identical': sa.get(k) == sb.get(k)} for k in sorted(set(sa) | set(sb))}
    report = {'schema': 1, 'artifacts': artifacts, 'files': None, 'accepted': [], 'findings': []}
    if x.root_a and x.root_b:
        ta, tb = tree(x.root_a), tree(x.root_b)
        differ = sorted(k for k in set(ta) | set(tb) if ta.get(k) != tb.get(k))
        ra, fa = owners(x.root_a)
        rb, _ = owners(x.root_b)
        key_pkgs = {fa[f] for f in KEY_FILES if f in fa}
        changed_pkgs = sorted(p for p in set(ra) | set(rb) if ra.get(p) != rb.get(p))
        report['files'] = {'compared': len(set(ta) | set(tb)), 'differ': differ,
                           'key_packages': sorted(key_pkgs), 'changed_packages': changed_pkgs}
        sig_only = [p for p in changed_pkgs if p in ra and p in rb and db_signature_only(ra[p], rb[p], KEY_FILES)]
        for f in differ:
            if f in KEY_FILES:
                report['accepted'].append(f'{f}: per-build package-signing key')
            elif f == DB and set(changed_pkgs) == set(sig_only):
                report['accepted'].append(f'{f}: signature-dependent fields only ({", ".join(sig_only)})')
            elif f == SCRIPTS and scripts(x.root_a) == scripts(x.root_b):
                report['accepted'].append(f'{f}: script names carry package identities; contents identical')
            else:
                owner = fa.get(f)
                report['findings'].append(f'{f} differs' + (f' (package {owner})' if owner else ''))
        for p in changed_pkgs:
            if p not in sig_only:
                report['findings'].append(f'package {p} differs beyond signature fields')
        report['files']['content_identity'] = {'a': content_identity(ta, x.root_a), 'b': content_identity(tb, x.root_b)}
        if report['files']['content_identity']['a'] != report['files']['content_identity']['b'] and not report['findings']:
            report['findings'].append('content identity differs')
    # The root image and the UBI image that carries it differ only through the accepted
    # file differences; the boot image has no such cause and must be bit-identical.
    for k, v in artifacts.items():
        if v['identical']:
            continue
        if report['files'] is not None and not report['findings'] and k in ('rootfs.squashfs', 'rootfs_a.ubi'):
            report['accepted'].append(f'artifact {k}: differs only through the accepted signing-key differences')
        else:
            report['findings'].append(f'artifact {k} differs')
    report['reproducible'] = not report['findings']
    report['bit_identical'] = all(v['identical'] for v in artifacts.values())
    x.output.write_text(json.dumps(report, indent=1) + '\n')
    print(json.dumps({k: report[k] for k in ('bit_identical', 'reproducible', 'accepted', 'findings')}, indent=1))
    sys.exit(0 if report['reproducible'] else 1)


if __name__ == '__main__':
    main()
