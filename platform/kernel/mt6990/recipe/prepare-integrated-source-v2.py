#!/usr/bin/env python3
"""Compose the integrated.2 MT6990 kernel source from an admitted integrated.1 source.

Input: a kernel tree whose complete inventory is the admitted mt6990-integrated-source-v1
(integrated-source.lock.json, checked by verify-integrated-source.py, including the exact
rewind of every integrated.1 layer). Output: the same tree with exactly two declared,
hardware-proven stages applied (ER701, 7-8 Dec 2026), and a receipt that a later lock pins:

1. MED owner include: the 30 Nov SSR1 bank correction (3059493e) and the 7 Dec slot return
   (b2212668); modem downlink no longer stalls after 5,749 packets
   (er701-product1-t830-downlink-fixed-20261207.json).
2. Native PPE refresh to the current locked implementation: GDMA both-unicast selection
   (upload in hardware) and the native-ft-frontend-v3 takeover (binding survives firewall4
   reloads), with the Ethernet pause/resume hooks (er701-native-ppe-both-directions-20261208.json,
   er701-native-ppe-boot-binding-20261208.json).

Any other difference between input and output inventories is refused. The receipt records
every changed file's before/after SHA-256, the input and output inventory identities and
entry counts. Config, release string and built-in initramfs are build inputs, not source,
and are declared by the cohort, not here. Not a compilation, cohort or hardware
qualification.
"""
import argparse
import json
import runpy
from pathlib import Path

HERE = Path(__file__).resolve()
MT6990 = HERE.parents[1]
KERNEL = MT6990.parent
SOURCE = runpy.run_path(str(KERNEL / 'common/source/compose.py'))
VERIFY_V1 = runpy.run_path(str(MT6990 / 'tools/verify-integrated-source.py'))
REFRESH = runpy.run_path(str(HERE.parent / 'refresh-native-ppe.py'))


def compose(tree, git, v1_lock, ppe=KERNEL / 'common/ppe'):
    """Plan and apply the v2 stages; return the receipt. Every input check and stage plan
    runs before any file is written; the final inventory comparison runs after."""
    before = SOURCE['inventory'](tree)
    v1 = VERIFY_V1['verify'](before, v1_lock)
    med_out, med_receipt = REFRESH['plan_med'](tree, ppe, git)
    med_after = next(iter(med_out.values())) if med_out else None
    ppe_out, ppe_receipt = REFRESH['plan_ppe'](tree, ppe, git, med_after=med_after)
    outputs = {**med_out, **ppe_out}
    if len(outputs) != len(med_out) + len(ppe_out):
        raise SystemExit('STOP: stages overlap')
    rel = {p: p.relative_to(tree).as_posix() for p in outputs}
    expected = {rel[p]: REFRESH['sha'](raw) for p, raw in outputs.items()}
    for path, raw in outputs.items():
        path.write_bytes(raw)
    after = SOURCE['inventory'](tree)
    changed = {n for n in set(before) | set(after) if before.get(n) != after.get(n)}
    if changed != set(expected) or any(after[n].get('sha256') != h for n, h in expected.items()):
        raise SystemExit('STOP: output differs outside the declared stages: '
                         + ', '.join(sorted(changed ^ set(expected))[:10]))
    files = {n: {'before': before[n]['sha256'], 'after': after[n]['sha256'], 'mode': after[n]['mode']}
             for n in sorted(changed)}
    return {
        'version': 1, 'soc': 'mt6990', 'source-id': 'mt6990-integrated-source-v2',
        'input': {'source-id': 'mt6990-integrated-source-v1',
                  'source-inventory-sha256': v1['source-inventory-sha256'],
                  'source-entries': v1['source-entries'],
                  'integrated-1-layers-reversed-exactly': v1['all-composition-layers-reversed-exactly']},
        'stages': [
            {'id': 'med-owner-ssr1-slot-return', 'commits': ['3059493e', 'b2212668'], 'receipt': med_receipt},
            {'id': 'native-ppe-refresh', 'from': REFRESH['OLD'],
             'locks': sorted({lock for lock, _ in REFRESH['LOCKS'].values()}
                             | {'host/native-eth-source.lock.json', 'mdma/med-owner-source.lock.json'}),
             'receipt': ppe_receipt}],
        'files': files,
        'source-inventory-sha256': SOURCE['identity'](after),
        'source-entries': len(after),
        'undeclared-source-changes': False,
        'compiled': False, 'hardware-qualified': False, 'deployment-authorised': False,
    }


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--tree', type=Path, required=True, help='linux/ of the integrated.1 source')
    ap.add_argument('--git', type=Path, required=True, help='repository holding 5c5461d6, 818c9095, 3059493e')
    ap.add_argument('--v1-lock', type=Path, default=MT6990 / 'integrated-source.lock.json')
    ap.add_argument('--receipt', type=Path, required=True)
    a = ap.parse_args()
    if a.receipt.exists():
        raise SystemExit('STOP: receipt exists')
    receipt = compose(a.tree, a.git, json.loads(a.v1_lock.read_text()))
    a.receipt.write_text(json.dumps(receipt, indent=1) + '\n')
    print('integrated.2 source:', len(receipt['files']), 'files changed; inventory',
          receipt['source-inventory-sha256'], receipt['source-entries'], 'entries')
