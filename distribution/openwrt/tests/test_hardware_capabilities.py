#!/usr/bin/env python3
"""hardware-capabilities.py: alternative switch implementations must match the cohort."""
import json, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / 'distribution/openwrt/tools/hardware-capabilities.py'
base = (ROOT / 'devices/e5-250ma/distribution.toml').read_text()


def run(features, switch_state=None):
    with tempfile.TemporaryDirectory(dir=ROOT) as d:
        p = Path(d) / 'p.toml'
        lines = [l for l in base.splitlines() if not l.startswith('features =')]
        at = next((i for i, l in enumerate(lines) if l.startswith('[')), len(lines))  # top-level key: before any table
        lines.insert(at, 'features = ' + json.dumps(features))
        if switch_state is not None:
            manifest = Path(d) / 'manifest.json'
            manifest.write_text(json.dumps({'features': {'features': {'ethernet-switch': {
                'selection': 'selected', 'state': switch_state,
                'components': [{'symbol': 'CONFIG_NET_DSA'}, {'symbol': 'CONFIG_NET_DSA_MT7530'}]}},
                'board-contracts': {}, 'hardware-qualified': False}}))
            lines = [l if not l.startswith('kernel_cohort_manifest =') else
                     'kernel_cohort_manifest = ' + json.dumps(str(manifest.relative_to(ROOT))) for l in lines]
        p.write_text('\n'.join(lines) + '\n')
        r = subprocess.run([sys.executable, '-I', str(TOOL), '--product', str(ROOT), '--device-profile', str(p.relative_to(ROOT))],
                           capture_output=True, text=True)
        return r.returncode, json.loads(r.stdout)['findings']


n = 0
# The profile's own cohort decides which switch implementation matches it (combined.1: DSA).
dsa = 'switch-dsa' in next(l for l in base.splitlines() if l.startswith('features ='))
match, other = ('switch-dsa', 'switch-swconfig') if dsa else ('switch-swconfig', 'switch-dsa')
for feats, ok, needle in [(['router', match], True, None),
                          (['router', other], False, 'not [\'CONFIG_SWCONFIG\'' if dsa else 'not [\'CONFIG_NET_DSA\']'),
                          (['switch-dsa', 'switch-swconfig'], False, 'mutually exclusive'),
                          (['no-such-feature'], False, 'no catalogue mapping')]:
    rc, f = run(feats)
    n += 1
    if (rc == 0) != ok or (needle and not any(needle in x for x in f)):
        sys.exit(f'FAIL {feats}: {rc} {f}')
# A native core plus matching modules is complete; partial support still refuses.
for state, ok in [('built-in-and-modular', True), ('partial', False)]:
    rc, findings = run(['router', 'switch-dsa'], state)
    n += 1
    if (rc == 0) != ok:
        sys.exit(f'FAIL mixed native feature {state}: {rc} {findings}')
print(f'{n} hardware capability checks passed')
