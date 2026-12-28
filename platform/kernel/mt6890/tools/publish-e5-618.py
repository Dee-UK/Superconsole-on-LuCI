#!/usr/bin/env python3
"""Write the E5 6.18 release record from an archived linux618-kernel build; never deploy it."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import re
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
tool = lambda path: runpy.run_path(str(path))


def framing(artifacts):
    packer = REPO / 'distribution/openwrt/targets/common/android_bootimg_v2.py'
    api = tool(packer)
    kernel, dt = ((artifacts / n).read_bytes() for n in ('Image.gz', 'kernel-runtime-calibration.dtimg'))
    image = api['pack'](kernel, dt, 'mt6890', 'bootopt=64S3,32N2,64N2', 0x40000000, 0x80000,
                        0x1000000, 0xf00000, 0x2f00000, 0x1f00000, 0x20000, 2048)
    ok, parsed, again = api['reproduce'](image)
    if not ok or again != image or parsed['kernel'] != kernel or parsed['dtb'] != dt or len(image) >= 33554432:
        raise ValueError('boot image framing differs')
    return {'version': 1, 'packer-source-sha256': sha(packer.read_bytes()), 'kernel-image-sha256': sha(kernel),
            'dt-image-sha256': sha(dt), 'unsigned-container-sha256': sha(image), 'unsigned-bytes': len(image),
            'boot-partition-bytes': 33554432, 'page-bytes': 2048, 'roundtrip-byte-identical': True,
            'hardware-qualified': False, 'deployment-authorised': False}


def manifest(job, artifacts, commit):
    """Add the framing receipt and checksums to artifacts, and return the checked record."""
    art = lambda name: load(artifacts / name)
    report = art('module-cohort.json')
    profile = art('profile.json')
    freeze = profile['board-contracts']['alpha-freeze']
    release = report['kernel_release']
    rev = re.fullmatch(r'6\.18\.44-sc-mt6890\.([1-9][0-9]*)', release)
    if (not rev or profile['device'] != 'e5-250ma' or freeze['kernel-release'] != release
            or freeze['cohort-id'] != 'e5-' + release or freeze['binary-source-cohort'] != job['id']):
        raise ValueError('E5 release identity does not match the archived job')
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(artifacts / 'modules.tar.gz') as archive:
            archive.extractall(tmp, filter='data')
        if tool(COMMON / 'tools/verify-cohort.py')['verify'](artifacts / 'Module.symvers', Path(tmp),
                report['kernel_release'], config=artifacts / 'kernel.config') != report:
            raise ValueError('module closure differs')
    (artifacts / 'boot-framing.json').write_bytes(encoded(framing(artifacts)))
    old = load(BASE / 'cohorts/e5-motor-1.json')
    features = art('features.json')
    names = ('hardware-identity', 'wireless-calibration', 'wireless-firmware')
    if any(features['board-contracts'][n] != old['features']['board-contracts'][n] for n in names):
        raise ValueError('device identity, calibration or firmware contract changed')
    m, spec, archive = copy.deepcopy(old), job['spec'], job['archived']
    m.update({'cohort-id': freeze['cohort-id'], 'kernel-release': release, 'features': features})
    m['build'] = {'id': job['id'], 'source-commit': spec['source']['commit'], 'source-tree': spec['source']['tree'],
        'clean-source-worktree': True, 'profile-sha256': spec['profile_sha256'], 'inputs': spec['inputs'],
        'recipe-sha256': spec['recipe_sha256'], 'worker': spec['env'], 'worker-definition-sha256': spec['env_sha256'],
        'archive-host': archive['nas_host'], 'archive-path': archive['nas_path'],
        'archive-manifest-sha256': archive['manifest_sha256'], 'capability-description-commit': commit}
    m['profile']['source-composition'] = 'Upstream 6.18.44 with the common MT6890 board support and native packet acceleration'
    m['device-tree'] = {'artifacts': ['kernel-runtime-calibration.dtb', 'kernel-runtime-calibration.dtimg'],
        'status': 'motor.1 table with motor limits and guarded AB0 selection per e5-618-board.contract.json',
        'receipt': 'wireless-calibration-dt.json', 'contains-embedded-unit-radio-calibration': False,
        'hardware-qualified': False}
    m['capabilities']['native-ppe'] = 'Seen carrying traffic on the E5 with the previous 6.18 build; see platform/kernel/mt6890/README.md'
    m['qualification'] = {'published-target': 'platform-alpha', 'targets': old['qualification']['targets'],
        'observed': ['%d modules and %d imports rechecked' % (report['module_count'], report['versioned_imports_matching']),
                     'boot_a write window checked against the driver source; see e5-boot-write.txt'],
        'limits': ['This kernel has not run on hardware; the results in platform/kernel/mt6890/README.md are for an earlier 6.18 build',
                   'Writing boot_a from Linux, motor moves beyond 2,130 steps and long-term load are untested'],
        'hardware-qualified': False, 'deployment-authorised': False}
    a = m['assembly']
    a.update({'freeze-id': 'e5-618-' + rev[1], 'binary-source-cohort': job['id'],
              'binary-artifacts': {n: h for n, h in job['artifact_sums'].items()},
              'features-artifact': 'features.json', 'profile-artifact': 'profile.json'})
    contract = tool(COMMON / 'tools/assembly-contract.py')
    a['consumer-contracts'] = {n: contract['canonical'](features['board-contracts'][n]) for n in names}
    a['consumer-contracts']['ethernet-switch'] = contract['canonical'](contract['switch_consumer_contract'](m))
    m['artifacts'] = {p.name: sha(p.read_bytes()) for p in sorted(artifacts.iterdir()) if p.name != 'SHA256SUMS'}
    sums = ''.join(h + '  ' + n + '\n' for n, h in sorted(m['artifacts'].items())).encode()
    (artifacts / 'SHA256SUMS').write_bytes(sums)
    m['artifacts']['SHA256SUMS'] = sha(sums)
    tool(COMMON / 'tools/verify-artifacts.py')['verify'](m, artifacts, True, 'platform-alpha')
    return m


def lock_for(m, raw, cas, commit):
    """The distribution build reads this lock; cas is the packaged record's catalogue entry."""
    a, art = m['assembly'], m['artifacts']
    return {'version': 1, 'status': 'frozen', 'integration-target': 'platform-alpha', 'cohort-id': m['cohort-id'],
        'manifest': f"platform/kernel/mt6890/cohorts/{a['freeze-id']}.json", 'manifest-sha256': sha(raw),
        'cas': {'id': m['cohort-id'], **cas, 'format': 'tar', 'private': True, 'release-directory': 'cohort'},
        'contract-version': 3, 'admission-stage': 'kernel-input', 'qualification-target': 'platform-alpha',
        'verifier-source-commit': commit, 'binary-source-cohort': a['binary-source-cohort'],
        'compiler-source-commit': m['build']['source-commit'], 'original-scbuild-job': m['build']['id'],
        'kernel-release': m['kernel-release'], 'kernel-image-sha256': art['Image.gz'],
        'module-cohort-sha256': art['module-cohort.json'], 'device-tree-artifacts': m['device-tree']['artifacts'],
        'runtime-kernel-notes-sha256': art['kernel.notes'], 'consumer-contracts': a['consumer-contracts'],
        'runtime-image-admission-required': True, 'required-runtime-checks': a['required-runtime-checks'],
        'assembly-version': 3, 'hardware-identity-version': 2, 'runtime-image-version': 2,
        'hardware-qualified': False, 'deployment-authorised': False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--job', type=Path, required=True, help='controller job.json of the new build')
    p.add_argument('--artifacts', type=Path, required=True, help='a copy of the archived files; receipts are added')
    p.add_argument('--package', type=Path, required=True, help='output tar for the CAS')
    a = p.parse_args()
    git = lambda *args: subprocess.check_output(['git', '-C', str(REPO), *args], text=True).strip()
    commit = git('rev-parse', 'HEAD')
    job = tool(BASE / 'tools/publish-sspm-alpha.py')['verify_job'](a.job, a.artifacts)
    m = manifest(job, a.artifacts, commit)
    tag = m['assembly']['freeze-id']
    record = BASE / 'cohorts' / f'{tag}.json'
    lock = REPO / 'devices/e5-250ma' / f'{tag}-kernel.lock.json'
    if record.exists() or lock.exists() or a.package.exists():
        raise ValueError('refusing to overwrite a frozen E5 release')
    package = tool(COMMON / 'tools/package-cohort.py')
    (a.artifacts / 'SHA256SUMS').unlink()  # the packager writes its own and checks it
    package['archive'](a.package, package['payloads'](a.artifacts.resolve(), m['artifacts'], {}))
    raw = encoded(m)
    record.write_bytes(raw)
    cas = {'sha256': sha(a.package.read_bytes()), 'bytes': a.package.stat().st_size}
    lock.write_bytes(encoded(lock_for(m, raw, cas, commit)))
    print(m['cohort-id'], len(m['artifacts']), 'files', cas['sha256'])


if __name__ == '__main__':
    main()
