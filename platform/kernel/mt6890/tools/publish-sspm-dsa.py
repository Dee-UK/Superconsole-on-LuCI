#!/usr/bin/env python3
"""Publish a separately versioned, reproduced DSA SSPM correction; never deploy."""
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
sha = lambda b: hashlib.sha256(b).hexdigest()
load = lambda p: json.loads(p.read_text())
write = lambda p, v: p.write_text(json.dumps(v, indent=2) + '\n')


def publish(jobpath, repropath, artifacts, reproartifacts, output, evidence):
    if output.exists() or evidence.exists() or (artifacts / 'boot-memory.json').exists():
        raise ValueError('publication output already exists')
    verify_job = runpy.run_path(str(BASE / 'tools/publish-sspm-alpha.py'))['verify_job']
    job = verify_job(jobpath, artifacts)
    repro = verify_job(repropath, reproartifacts)
    # reproduce --archive records an explicit false disposition where a normal
    # build omits the default. This flag cannot change compiler inputs. Admit
    # only false/absent; every other spec field must still match exactly.
    specs = [copy.deepcopy(j['spec']) for j in (job, repro)]
    for spec in specs:
        if spec.pop('no_archive', False) is not False:
            raise ValueError('archive disposition is not the verified default')
    if job['id'] == repro['id'] or specs[0] != specs[1] or job['artifact_sums'] != repro['artifact_sums']:
        raise ValueError('two independent identical-input byte-identical jobs required')
    if job['target'] != 'e5-250ma' or job['kind'] != 'sspm-dsa':
        raise ValueError('wrong corrective build kind')
    old = load(BASE / 'cohorts/e5-dsa-4.json')
    changed = sorted(n for n, h in old['artifacts'].items() if job['artifact_sums'].get(n) != h)
    if changed != ['Image.gz', 'System.map']:
        raise ValueError('correction changed existing DSA features/modules/DT/bootstrap')
    report = load(artifacts / 'module-cohort.json')
    if (report['module_count'], report['versioned_imports_matching']) != (58, 3247):
        raise ValueError('DSA module closure differs')
    with tempfile.TemporaryDirectory() as directory:
        target = Path(directory)
        with tarfile.open(artifacts / 'modules.tar.gz') as archive:
            archive.extractall(target, filter='data')
        actual = runpy.run_path(str(COMMON / 'tools/verify-cohort.py'))['verify'](
            artifacts / 'Module.symvers', target, '6.12.112')
        if actual != report:
            raise ValueError('independent module CRC recomputation differs')
    warnings = runpy.run_path(str(COMMON / 'tools/check-warnings.py'))['compare'](
        Path(job['log']).read_text(), load(REPO / 'qualification/kernel/compiler-warnings-v1.json'),
        'e5-250ma-dsa')
    if not warnings['passed']:
        raise ValueError('new/increased compiler warnings')
    memory = runpy.run_path(str(COMMON / 'reserved-memory/qualify.py'))['qualify'](artifacts)
    write(artifacts / 'boot-memory.json', memory)
    sums = dict(job['artifact_sums'])
    sums['boot-memory.json'] = sha((artifacts / 'boot-memory.json').read_bytes())
    (artifacts / 'SHA256SUMS').write_text(''.join(h + '  ' + n + '\n' for n, h in sorted(sums.items())))
    manifest = copy.deepcopy(old)
    manifest['cohort-id'] = 'e5-6.12.112-sc-dsa.5'
    archive, spec = job['archived'], job['spec']
    manifest['build'] = {
        'id': job['id'], 'source-commit': spec['source']['commit'],
        'source-tree': spec['source']['tree'], 'clean-source-worktree': True,
        'profile-sha256': spec['profile_sha256'], 'inputs': spec['inputs'],
        'recipe-sha256': spec['recipe_sha256'], 'worker': spec['env'],
        'worker-definition-sha256': spec['env_sha256'],
        'archive-host': archive['nas_host'], 'archive-path': archive['nas_path'],
        'archive-manifest-sha256': archive['manifest_sha256'],
        'capability-description-commit': subprocess.check_output(
            ['git', '-C', str(REPO), 'rev-parse', 'HEAD'], text=True).strip(),
        'capability-description-scope': 'Reproduced SSPM correction only; exact DSA.4 config/features/modules/DT/bootstrap retained. Derived boot-memory evidence adds no compiled payload change.'}
    manifest['artifacts'] = sums
    manifest['qualification']['observed'] += [
        'Two clean identical-input native jobs reproduce all 49 compiler artifacts byte for byte',
        'Only Image.gz and System.map differ from DSA.4; all selected features, 58 modules/3247 CRC imports and board inputs remain identical',
        'Checked SSPM source, actual-routine regression and full reserved-memory geometry admitted in boot-memory.json',
        'Matching module CRC closure independently recomputed from every module']
    manifest['qualification']['compiler-warnings'] = warnings
    manifest['qualification']['limits'] = [
        line for line in manifest['qualification']['limits']
        if line != 'No frozen-source second build performed for this new runtime cohort at publication']
    manifest['qualification']['limits'] += [
        'Corrective boot-memory software qualification is not a successful boot or physical DSA migration; hardware approval remains required',
        'Frozen Alpha.1 and corrective Alpha.2 remain unchanged; first Platform Alpha continues selecting swconfig']
    runpy.run_path(str(COMMON / 'tools/verify-artifacts.py'))['verify'](manifest, artifacts)
    write(output, manifest)
    result = {
        'version': 1, 'cohort-id': manifest['cohort-id'], 'original-job': job['id'],
        'reproduction-job': repro['id'], 'native-artifacts-byte-identical': len(job['artifact_sums']),
        'spec-comparison': 'All fields identical except omitted versus explicit false no_archive; both independently archived and verified',
        'changed-original-artifacts': changed, 'published-artifacts': len(sums),
        'module-count': 58, 'crc-imports': 3247, 'compiler-warnings': warnings,
        'boot-memory-qualified': True, 'integration-scope': 'module-packaging',
        'hardware-qualified': False, 'deployment-authorised': False}
    write(evidence, result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('job', 'reproduction-job', 'artifacts', 'reproduction-artifacts', 'manifest', 'evidence'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    result = publish(args.job, args.reproduction_job, args.artifacts,
                     args.reproduction_artifacts, args.manifest, args.evidence)
    print(result['cohort-id'], result['native-artifacts-byte-identical'], 'native artifacts reproduced; no hardware claim')
