#!/usr/bin/env python3
"""Frozen kernel lock admission (ADR-0020), as the distribution recipe applies it.

  check-kernel-lock.py PRODUCT LOCK COHORT_ID MANIFEST QUALIFICATION_TARGET COHORT_DIR

The lock must be frozen for exactly this cohort, manifest and qualification target; the
manifest, Image.gz and kernel.notes must carry the locked hashes; the source snapshot must
hold the frozen kernel-input verifier at kernel-verifier/<commit>. Prints that verifier's
tools directory; exits non-zero with the differences otherwise.
"""
import hashlib
import json
import sys
from pathlib import Path


def main():
    p, lock, cohort, manifest, target, art = sys.argv[1:]
    p, art = Path(p), Path(art)
    lk = json.loads((p / lock).read_text())
    h = lambda f: hashlib.sha256(Path(f).read_bytes()).hexdigest()
    want = {'cohort-id': cohort, 'manifest': manifest, 'qualification-target': target, 'status': 'frozen'}
    bad = {k: (lk.get(k), v) for k, v in want.items() if lk.get(k) != v}
    if h(p / manifest) != lk['manifest-sha256']:
        bad['manifest-sha256'] = 'differs'
    if h(art / 'Image.gz') != lk['kernel-image-sha256']:
        bad['kernel-image-sha256'] = 'differs'
    if h(art / 'kernel.notes') != lk['runtime-kernel-notes-sha256']:
        bad['runtime-kernel-notes-sha256'] = 'differs'
    kv = p / 'kernel-verifier' / lk['verifier-source-commit'] / 'platform/kernel/common/tools'
    if not (kv / 'verify-artifacts.py').is_file():
        bad['verifier-source'] = str(kv)
    if bad:
        sys.exit(f'ERROR: kernel lock {lock} not satisfied: {bad}')
    print(kv)


if __name__ == '__main__':
    main()
