#!/usr/bin/env python3
"""Consume SC-KERNEL hardware records for one device (reusable across devices).

Reads the cohort manifest (contract v2 `features`: selection, compiled state, board
contracts, hardware qualification) and, when SC-KERNEL has published it, a hardware
inventory record. Reports four separate levels per catalogue feature:

  fitted             physically present (inventory; 'unrecorded' until published)
  kernel             compiled state in the cohort (built-in, modular, partial, not-selected)
  board_bound        bound by the board profile (selection 'selected'; 'pending' is not)
  hardware_qualified qualified on hardware (cohort record)

Refuses (exit 1) a distribution feature whose catalogue features are not selected and
compiled. Never infers hardware facts itself.
"""
import argparse
import hashlib
import json
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--product', type=Path, required=True)
    p.add_argument('--device-profile', required=True)
    p.add_argument('--inventory', type=Path, help='SC-KERNEL hardware inventory record, if published')
    a = p.parse_args()
    profile = tomllib.loads((a.product / a.device_profile).read_text())
    manifest_path = a.product / profile['kernel_cohort_manifest']
    feats = json.loads(manifest_path.read_text())['features']
    fmap = json.loads((ROOT / 'feature-map.json').read_text())['features']
    inventory = json.loads(a.inventory.read_text()) if a.inventory else None
    fitted = (inventory or {}).get('features', {})
    qualified_all = feats.get('hardware-qualified') is True
    findings, rows = [], {}
    for name, f in sorted(feats['features'].items()):
        rows[name] = {
            'fitted': fitted.get(name, {}).get('fitted', 'unrecorded') if inventory else 'unrecorded',
            'kernel': f.get('state'),
            'board_bound': f.get('selection') == 'selected',
            'selection': f.get('selection'),
            'reason': f.get('reason'),
            'hardware_qualified': bool(f.get('hardware-qualified', qualified_all)),
        }
    for feature in profile['features']:
        if feature not in fmap:
            findings.append(f'distribution feature {feature} has no catalogue mapping (feature-map.json)')
            continue
        for k in fmap[feature]:
            r = rows.get(k)
            if r is None:
                findings.append(f'{feature}: catalogue feature {k} absent from the cohort manifest')
            elif not r['board_bound'] or r['kernel'] not in ('built-in', 'modular', 'built-in-and-modular'):
                findings.append(f'{feature}: {k} is {r["selection"]}/{r["kernel"]}, not board-bound and compiled')
    for catalogue, alts in json.loads((ROOT / 'feature-map.json').read_text()).get('alternatives', {}).items():
        chosen = [x for x in profile['features'] if x in alts]
        if len(chosen) > 1:
            findings.append(f'{catalogue}: alternatives {chosen} are mutually exclusive')
        for x in chosen:
            have = {c.get('symbol') for c in feats['features'].get(catalogue, {}).get('components', [])}
            if not have & set(alts[x]['cohort_symbols_any']):
                findings.append(f'{x}: the cohort implements {catalogue} with {sorted(have)}, not {alts[x]["cohort_symbols_any"]}')
    out = {'schema': 1, 'device': profile.get('openwrt_device'), 'cohort_manifest': profile['kernel_cohort_manifest'],
           'cohort_manifest_sha256': hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
           'inventory': str(a.inventory) if a.inventory else None,
           'inventory_sha256': hashlib.sha256(a.inventory.read_bytes()).hexdigest() if a.inventory else None,
           'board_contracts': feats.get('board-contracts', {}), 'capabilities': rows,
           'not_configured': sorted(k for k, r in rows.items() if not r['board_bound']), 'findings': findings}
    print(json.dumps(out, indent=2, sort_keys=True))
    sys.exit(1 if findings else 0)


if __name__ == '__main__':
    main()
