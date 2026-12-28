#!/usr/bin/env python3
"""Derive a new Y5 board cohort while preserving the accepted compiler payload."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess

BASE = Path(__file__).resolve().parents[1]
COMMON = BASE.parent / 'common'
REPO = BASE.parents[2]
BASELINE = BASE / 'cohorts/y5-memory-1.json'
COHORT = 'y5-6.12.112-sc-power.1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
load = lambda path: json.loads(path.read_text())
write = lambda path, value: path.write_text(json.dumps(value, indent=2) + '\n')


def publish(baseline, jobpath, artifacts, repropath, reproartifacts, output, manifest, evidence):
    if any(p.exists() for p in (output, manifest, evidence)):
        raise ValueError('publication output already exists')
    if sha(BASELINE.read_bytes()) != 'd6fdcd6222d8474340f94949b398c6a2ae04527a02cdc8fd7688e91614379041':
        raise ValueError('accepted baseline descriptor differs')
    old = load(BASELINE)
    checker = runpy.run_path(str(COMMON / 'tools/verify-artifacts.py'))['verify']
    checker(old, baseline)
    verify = runpy.run_path(str(BASE / 'tools/publish-sspm-alpha.py'))['verify_job']
    comparable = runpy.run_path(str(BASE / 'tools/publish-ppe-trial.py'))['comparable_spec']
    job, repro = verify(jobpath, artifacts), verify(repropath, reproartifacts)
    if (job['id'] == repro['id'] or comparable(job['spec']) != comparable(repro['spec']) or
            job['artifact_sums'] != repro['artifact_sums'] or
            job['target'] != 'y5-210mu' or job['kind'] != 'power-board'):
        raise ValueError('two clean identical-input byte-identical board jobs required')
    power = load(artifacts / 'power-domain-links.json')
    controls = load(artifacts / 'power-regression-controls.json')
    if (len(power['checked-links']) != 12 or power['native-binding-links-qualified'] is not True or
            controls != {'version': 1, 'original-wrong-domain-refused': True,
                         'lost-MSDC-hold-refused': True, 'hardware-qualified': False}):
        raise ValueError('native power-link regression proof missing')
    bindings = runpy.run_path(str(COMMON / 'tools/check-power-domains.py'))
    contract = load(BASE / 'dts/y5-power-domains.contract.json')
    tree = bindings['properties']((artifacts / 'kernel-native-board.dtb').read_bytes())
    # The header was independently captured from the accepted native build; its
    # exact bytes stay in private CAS. Verify its source pin in every receipt.
    if (power['binding-sha256'] != contract['binding-sha256'] or
            power['contract-sha256'] != sha((BASE / 'dts/y5-power-domains.contract.json').read_bytes())):
        raise ValueError('native domain binding source differs')
    normal = load(artifacts / 'power-board-dt.json')
    if (normal['version'] != 2 or normal['input-sha256'] != old['artifacts']['kernel-native-board.dtb'] or
            normal['contract-sha256'] != sha((BASE / 'dts/y5-native-power-v2.contract.json').read_bytes()) or
            normal['output-sha256'] != power['dtb-sha256'] or
            normal['created-leaf-nodes'] != ['/clkao/bring-up-pd-msdc']):
        raise ValueError('board correction source chain differs')
    # Recompute the complete declared mutation rather than trusting its receipt.
    transform = runpy.run_path(str(COMMON / 'tools/prepare-board-dt.py'))
    if tree != transform['expected']((baseline / 'kernel-native-board.dtb').read_bytes(),
                                    load(BASE / 'dts/y5-native-power-v2.contract.json')):
        raise ValueError('unexpected board mutation')
    output.mkdir()
    for source, names in ((baseline, old['artifacts']), (artifacts, job['artifact_sums'])):
        for name in names:
            if Path(name).name != name or name in ('.', '..'):
                raise ValueError('artifact is not flat')
            if name != 'SHA256SUMS':
                shutil.copyfile(source / name, output / name)
    for suffix in ('dtb', 'dtimg'):
        shutil.copyfile(baseline / ('kernel-native-board.' + suffix), output / ('kernel-memory1-board.' + suffix))
    final = {'version': 1, 'baseline-cohort': old['cohort-id'],
             'baseline-board': 'kernel-memory1-board.dtb', 'baseline-final-receipt': 'final-board-dt.json',
             'power-normalization': 'power-board-dt.json', 'power-links': 'power-domain-links.json',
             'sha256': power['dtb-sha256'], 'firmware-ready': False,
             'hardware-qualified': False, 'deployment-authorised': False}
    write(output / 'power-final-board.json', final)
    qualify = runpy.run_path(str(COMMON / 'reserved-memory/qualify.py'))['qualify']
    raw = qualify(output, 'kernel-native-board.dtb', None)
    framed = qualify(output, 'kernel-native-board.dtb', 'kernel-native-board.dtimg')
    if raw['dt'] != load(baseline / 'boot-memory.json')['dt']:
        raise ValueError('board correction changed reserved-memory geometry')
    write(output / 'boot-memory.json', raw)
    write(output / 'boot-memory-framed.json', framed)
    hashes = {p.name: sha(p.read_bytes()) for p in sorted(output.iterdir())}
    changed = sorted(n for n, value in old['artifacts'].items() if n != 'SHA256SUMS' and hashes.get(n) != value)
    if changed != ['BUILD-STATUS.txt', 'boot-memory-framed.json', 'boot-memory.json', 'kernel-native-board.dtb', 'kernel-native-board.dtimg']:
        raise ValueError('board-only candidate changed compiler payload or unrelated evidence')
    sums = ''.join(value + '  ' + name + '\n' for name, value in sorted(hashes.items())).encode()
    (output / 'SHA256SUMS').write_bytes(sums); hashes['SHA256SUMS'] = sha(sums)
    result = copy.deepcopy(old)
    result['cohort-id'] = COHORT
    result['artifacts'] = hashes
    result['build']['board-preparation'] = {'job': job['id'], 'reproduction-job': repro['id'],
        'source-commit': job['spec']['source']['commit'], 'clean-source-worktree': True,
        'inputs': job['spec']['inputs'], 'recipe-sha256': job['spec']['recipe_sha256'],
        'archive-manifest-sha256': job['archived']['manifest_sha256'],
        'reproduction-archive-manifest-sha256': repro['archived']['manifest_sha256'],
        'description-commit': subprocess.check_output(['git', '-C', str(REPO), 'rev-parse', 'HEAD'], text=True).strip(),
        'baseline-cohort': old['cohort-id'], 'baseline-manifest-sha256': sha(BASELINE.read_bytes()),
        'scope': 'External board-only derivation; original kernel compiler provenance retained, no new C compilation'}
    result['device-tree'].update({'status': 'SGMII1 TOP native binding corrected; separate existing MSDC lifetime hold preserved; all unrelated board data/reservations preserved',
        'base-final-receipt': 'final-board-dt.json', 'final-receipt': 'power-final-board.json',
        'power-binding-contract': 'platform/kernel/mt6890/dts/y5-power-domains.contract.json',
        'power-correction-contract': 'platform/kernel/mt6890/dts/y5-native-power-v2.contract.json',
        'power-receipt': 'power-domain-links.json'})
    result['qualification']['observed'] = [
        'Historical accepted memory.1 compiler/software qualification retained: exact Image/config/System.map/Module.symvers/modules/features bytes unchanged',
        'Two independent clean source-identified board jobs reproduce every new compiler-tool/DT/test artifact',
        'Native DTC board v2 tests and twelve actual-header power links pass; original wrong domain and loss of MSDC hold refused',
        'Full DT-property and reserved-memory comparison preserves every unrelated property and reservation']
    result['qualification']['limits'] += ['External DT-only successor: not a new C compilation or hardware qualification; LK/storage/root/signature/recovery gates remain open']
    checker(result, output)
    write(manifest, result)
    receipt = {'version': 1, 'cohort-id': COHORT, 'baseline': old['cohort-id'], 'jobs': [job['id'], repro['id']],
               'board-artifacts-reproduced': len(job['artifact_sums']), 'changed-baseline-artifacts': changed,
               'release-artifacts': len(hashes), 'kernel-config-modules-byte-identical': True,
               'native-power-links': 12, 'reserved-memory-preserved': True,
               'new-kernel-C-compilation': False, 'firmware-assembly-admitted': False,
               'hardware-qualified': False, 'deployment-authorised': False}
    write(evidence, receipt)
    return receipt


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('baseline', 'job', 'artifacts', 'reproduction-job', 'reproduction-artifacts', 'output', 'manifest', 'evidence'):
        p.add_argument('--' + name, type=Path, required=True)
    a = p.parse_args()
    print(json.dumps(publish(a.baseline, a.job, a.artifacts, a.reproduction_job,
                             a.reproduction_artifacts, a.output, a.manifest, a.evidence)))
