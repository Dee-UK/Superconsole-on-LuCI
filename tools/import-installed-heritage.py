#!/usr/bin/env python3
"""Import files exactly as installed on an accepted heritage unit into the product's system
UI layer (product/superconsole/system-ui), recording provenance.

  import-installed-heritage.py --root EXTRACTED_ROOT --area NAME PATH[=DEST]...

EXTRACTED_ROOT is the unit's root filesystem extracted from its backup (persistent94: the
accepted E5 composition, 26 Nov 2026). Each PATH (relative to the root) is copied to
system-ui/root/PATH unchanged; PROVENANCE.json records its SHA-256, the apk package that
installed it (from the root's own package database) and the area it belongs to. Files are
reused byte for byte; a later adaptation is recorded under 'changes' by whoever makes it.
PATH=DEST installs a heritage file that replaced a stock file at DEST instead, so the stock
package keeps its own file; the record notes the original path and a menu override points at it.
"""
import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

DEST = Path(__file__).resolve().parents[1] / 'product/superconsole/system-ui'


def owners(root):
    out, pkg, d = {}, None, None
    db = root / 'lib/apk/db/installed'
    for line in db.read_text(errors='replace').splitlines():
        if line.startswith('P:'):
            pkg = line[2:]
        elif line.startswith('F:'):
            d = line[2:]
        elif line.startswith('R:') and pkg:
            out[d + '/' + line[2:]] = pkg
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--root', required=True, type=Path)
    ap.add_argument('--area', required=True)
    ap.add_argument('--source', default='persistent94 rootfs_a backup (private/e5-250ma/backups/platform-alpha-3-before-20261129T101529Z), root 12cb9510')
    ap.add_argument('paths', nargs='+')
    a = ap.parse_args()
    own = owners(a.root)
    prov_path = DEST / 'PROVENANCE.json'
    prov = json.loads(prov_path.read_text()) if prov_path.exists() else {
        'schema': 1, 'package': 'luci-app-superconsole-system', 'source': a.source, 'changes': [], 'files': {}}
    for arg in a.paths:
        rel, _, dest = arg.partition('=')
        rel, dest = rel.lstrip('/'), (dest or rel).lstrip('/')
        src = a.root / rel
        if not src.is_file():
            sys.exit('missing in root: ' + rel)
        dst = DEST / 'root' / dest
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        dst.chmod(src.stat().st_mode & 0o777)
        rec = {'sha256': hashlib.sha256(src.read_bytes()).hexdigest(),
               'installed_by': own.get(rel, 'unknown'), 'area': a.area}
        if dest != rel:
            rec['installed_at'] = rel
        prov['files'][dest] = rec
    prov['files'] = dict(sorted(prov['files'].items()))
    prov_path.write_text(json.dumps(prov, indent=1) + '\n')
    print('%d files imported for %s; %d in the layer' % (len(a.paths), a.area, len(prov['files'])))


if __name__ == '__main__':
    main()
