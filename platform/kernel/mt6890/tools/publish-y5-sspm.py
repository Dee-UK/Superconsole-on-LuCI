#!/usr/bin/env python3
"""Publish an independently reproduced common-SSPM Y5 module cohort; never deploy."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tarfile
import tempfile

BASE = Path(__file__).resolve().parents[1]
COMMON = BASE.parent / 'common'
REPO = BASE.parents[2]
sha = lambda raw: hashlib.sha256(raw).hexdigest()
load = lambda path: json.loads(path.read_text())
encoded = lambda value: (json.dumps(value, indent=2) + '\n').encode()


def publish(jobpath, repropath, artifacts, reproartifacts, output, evidence):
    if output.exists() or evidence.exists():
        raise ValueError('Y5 publication output exists')
    verify = runpy.run_path(str(BASE / 'tools/publish-sspm-alpha.py'))['verify_job']
    comparable = runpy.run_path(str(BASE / 'tools/publish-ppe-trial.py'))['comparable_spec']
    job, repro = verify(jobpath, artifacts), verify(repropath, reproartifacts)
    if (job['id'] == repro['id'] or comparable(job['spec']) != comparable(repro['spec']) or
            job['artifact_sums'] != repro['artifact_sums'] or
            job['target'] != 'y5-210mu' or job['kind'] != 'sspm-native'):
        raise ValueError('two clean independently archived identical-input Y5 corrections required')
    old = load(BASE / 'cohorts/y5-native-1.json')
    expected = (set(old['artifacts']) - {'SHA256SUMS'}) | {
        'sspm-source.json', 'sspm-regression-tests.txt',
        'boot-memory.json', 'board-test-receipt-policy.json'}
    if set(job['artifact_sums']) != expected:
        raise ValueError('Y5 native artifact inventory differs')
    # Preserve every original payload/DT/config/ABI/feature input. Only code and
    # its map, declared status text and the canonicalized test receipt can differ.
    changed = sorted(name for name, value in old['artifacts'].items()
                     if name != 'SHA256SUMS' and job['artifact_sums'].get(name) != value)
    if changed != ['BUILD-STATUS.txt', 'Image.gz', 'System.map', 'board-contract-tests.txt']:
        raise ValueError('Y5 correction changed unrelated native payload/contract: ' + repr(changed))
    report = load(artifacts / 'module-cohort.json')
    if (report['module_count'], report['versioned_imports_matching']) != (50, 2267):
        raise ValueError('Y5 native module closure differs')
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        with tarfile.open(artifacts / 'modules.tar.gz') as archive:
            archive.extractall(root, filter='data')
        actual = runpy.run_path(str(COMMON / 'tools/verify-cohort.py'))['verify'](
            artifacts / 'Module.symvers', root, '6.12.112')
        if actual != report:
            raise ValueError('independent native module/CRC recomputation differs')
    warnings = runpy.run_path(str(COMMON / 'tools/check-warnings.py'))['compare'](
        Path(job['log']).read_text(), load(REPO / 'qualification/kernel/compiler-warnings-v1.json'),
        'y5-210mu')
    if not warnings['passed']:
        raise ValueError('new/increased corrective Y5 diagnostics')
    memory = runpy.run_path(str(COMMON / 'reserved-memory/qualify.py'))['qualify'](
        artifacts, 'kernel-native-board.dtb', None)
    if load(artifacts / 'boot-memory.json') != memory or memory['boot-container-qualified'] is not False:
        raise ValueError('raw native memory/source proof differs or claims container admission')
    text = (artifacts / 'board-contract-tests.txt').read_text()
    policy = load(artifacts / 'board-test-receipt-policy.json')
    if (policy.get('version') != 1 or policy.get('tests') != 5 or
            policy.get('status') != 'success' or
            'Ran 5 tests (elapsed time excluded from artifact identity)\n' not in text or
            not text.endswith('\nOK\n')):
        raise ValueError('canonical board-test evidence incomplete')
    archive, spec = job['archived'], job['spec']
    manifest = copy.deepcopy(old)
    manifest['cohort-id'] = 'y5-6.12.112-sc-native.2'
    manifest['build'] = {'id': job['id'], 'source-commit': spec['source']['commit'],
        'source-tree': spec['source']['tree'], 'clean-source-worktree': True,
        'profile-sha256': spec['profile_sha256'], 'inputs': spec['inputs'],
        'recipe-sha256': spec['recipe_sha256'], 'worker': spec['env'],
        'worker-definition-sha256': spec['env_sha256'],
        'archive-manifest-sha256': archive['manifest_sha256'],
        'archive-host': archive['nas_host'], 'archive-path': archive['nas_path'],
        'capability-description-commit': subprocess.check_output(
            ['git', '-C', str(REPO), 'rev-parse', 'HEAD'], text=True).strip(),
        'capability-description-scope': 'Independent common SSPM safety correction and declared elapsed-time-only diagnostic canonicalization; native.1 payload/DT/config/modules preserved otherwise'}
    manifest['build']['feature-description'] = 'Exact immutable build-time features.json; no post-build regeneration'
    manifest['build']['packaging-sidecars'] = {
        'SHA256SUMS': 'Deterministic publisher hashes of all 50 native artifacts; excludes itself; no native payload modification'}
    manifest['profile']['source-composition'] += '; same checked SSPM source shared with E5, native raw-DT layout proof'
    manifest['artifacts'] = job['artifact_sums'].copy()
    sums = ''.join(value + '  ' + name + '\n' for name, value in sorted(manifest['artifacts'].items())).encode()
    (artifacts / 'SHA256SUMS').write_bytes(sums)
    manifest['artifacts']['SHA256SUMS'] = sha(sums)
    manifest['device-tree']['reserved-memory-receipt'] = 'boot-memory.json'
    manifest['capabilities']['compiled'] += [
        'Shared checked SSPM reserved-memory source and mandatory PM initialization error propagation; no board-specific fallback']
    manifest['qualification']['observed'] = [
        'Two independent clean identical-input full native jobs reproduce every compiler artifact',
        '50 matching modules/2267 CRC imports independently recomputed; native.1 modules/config/DT/features unchanged',
        'Common SSPM actual-routine regression, exact source pins and native raw-DT geometry/layout admitted',
        'Successful five-case native DTC board tests retain all output except declared elapsed time; raw stdout retained in engineering workspace',
        'No new/increased compiler diagnostics against the unchanged Y5 baseline']
    manifest['qualification']['limits'] = [line for line in old['qualification']['limits']
        if not line.startswith('Second clean identical-input reproduction')]
    manifest['qualification']['limits'] += [
        'Native DT/source/layout proof is not boot-container or firmware-assembly admission',
        'Corrected mandatory PM initialization and functional board behavior require separately approved hardware qualification']
    manifest['qualification']['compiler-warnings'] = warnings
    runpy.run_path(str(COMMON / 'tools/verify-artifacts.py'))['verify'](manifest, artifacts)
    output.write_bytes(encoded(manifest))
    result = {'version': 1, 'cohort-id': manifest['cohort-id'], 'original-job': job['id'],
        'reproduction-job': repro['id'], 'native-artifacts-byte-identical': len(job['artifact_sums']),
        'changed-original-artifacts': changed, 'published-artifacts': len(manifest['artifacts']),
        'module-count': 50, 'crc-imports': 2267, 'compiler-warnings': warnings,
        'raw-native-dt-memory-qualified': True, 'boot-container-qualified': False,
        'integration-scope': 'module-packaging', 'firmware-assembly-admitted': False,
        'hardware-qualified': False, 'deployment-authorised': False}
    evidence.write_bytes(encoded(result))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('job', 'reproduction-job', 'artifacts', 'reproduction-artifacts', 'manifest', 'evidence'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    result = publish(args.job, args.reproduction_job, args.artifacts,
                     args.reproduction_artifacts, args.manifest, args.evidence)
    print(result['cohort-id'], result['native-artifacts-byte-identical'], 'compiler artifacts reproduced; no firmware/hardware admission')
