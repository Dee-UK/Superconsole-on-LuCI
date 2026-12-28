#!/usr/bin/env python3
"""Publish an independently reproduced native PPE trial input, never deploy it."""
import argparse
import base64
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
COHORT = 'e5-6.12.112-sc-ppe-trial.1'
BINARY = 'e5-6.12.112-sc-native-ppe.1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
load = lambda path: json.loads(path.read_text())
encoded = lambda value: (json.dumps(value, indent=2) + '\n').encode()


def profile_for(job):
    frozen = load(COMMON / 'features/profiles/e5-platform-alpha-2.json')
    overlay = load(COMMON / 'features/profiles/e5-ppe-trial.overlay.json')
    base = COMMON / 'features/profiles/e5-250ma.json'
    if overlay['base-profile-sha256'] != sha(base.read_bytes()):
        raise ValueError('trial declarative base profile differs')
    # Frozen Alpha.2 intentionally retains its creation-time feature catalogue.
    # A new trial explicitly selects the complete current board catalogue while
    # preserving the three already agreed native image-consumption contracts.
    profile = copy.deepcopy(load(base))
    for name in ('hardware-identity', 'wireless-calibration', 'wireless-firmware', 'alpha-freeze'):
        profile['board-contracts'][name] = copy.deepcopy(frozen['board-contracts'][name])
    profile['features']['native-ppe'].update(overlay['features']['native-ppe'])
    profile['board-contracts']['alpha-freeze'].update({
        'cohort-id': COHORT, 'baseline-source': job['spec']['source']['commit'],
        'binary-source-cohort': BINARY,
        'scope': 'Independent native PPE hardware-trial input; frozen first-product Alpha.2 unchanged'})
    return profile


def expected_sources(artifacts):
    expected = {}
    abi = load(artifacts / 'path-abi-source.json')
    expected[abi['path']] = abi['after']
    for path, row in load(artifacts / 'native-path-source.json')['files'].items():
        expected[path] = row['after']
    for row in load(artifacts / 'resource-source.json')['changes']:
        expected[row['path']] = row['after']
    core = load(artifacts / 'native-core-source.json')['components']
    expected.update(core['ipv4'])
    for part in ('rule', 'engine', 'frontend'):
        expected.update({'drivers/net/mediatek-ppe/' + name: value
                         for name, value in core[part]['owned'].items()})
    for name in ('sspm-source.json', 'med-owner-source.json'):
        for path, row in load(artifacts / name)['files'].items():
            if name == 'sspm-source.json':
                path = 'drivers/misc/mediatek/sspm/v2/' + path
            expected[path] = row['after']
    expected.update(load(artifacts / 'eth-host-source.json')['outputs'])
    return expected


def check_regdb_rebinding(receipt, old, config_sha256):
    if receipt.get('config-sha256') != config_sha256:
        raise ValueError('regdb trust receipt describes another configuration')
    normalized = copy.deepcopy(receipt)
    normalized['config-sha256'] = old['artifacts']['kernel.config']
    if sha(encoded(normalized)) != old['artifacts']['regdb-certificates.json']:
        raise ValueError('trial changed regulatory trust source/payload')


def comparable_spec(spec):
    value = copy.deepcopy(spec)
    # The controller's official reproduce --archive records explicit false;
    # normal archived builds omit that default. It is not a compiler input.
    if value.pop('no_archive', False) is not False:
        raise ValueError('trial reproduction must retain verified archiving')
    return value


def publish(jobpath, repropath, artifacts, reproartifacts, derivedpath,
            reproderivedpath, output, binaryoutput, profileoutput):
    for path in (output, binaryoutput, profileoutput):
        if path.exists():
            raise ValueError('publication output exists')
    verify_job = runpy.run_path(str(BASE / 'tools/publish-sspm-alpha.py'))['verify_job']
    job, repro = verify_job(jobpath, artifacts), verify_job(repropath, reproartifacts)
    if (job['id'] == repro['id'] or comparable_spec(job['spec']) != comparable_spec(repro['spec']) or
            job['artifact_sums'] != repro['artifact_sums'] or
            job['target'] != 'e5-250ma' or job['kind'] != 'ppe-trial'):
        raise ValueError('two clean independent identical-input byte-identical PPE trial jobs required')
    derived, reproderived = load(derivedpath), load(reproderivedpath)
    if derived != reproderived:
        raise ValueError('independent native ELF/bootstrap/source derivations differ')
    old = load(BASE / 'cohorts/e5-alpha-2.json')
    unchanged = {'kernel-runtime-calibration.dtb', 'kernel-runtime-calibration.dtimg',
                 'wireless-calibration-dt.json', 'wireless-calibration-source.json',
                 'bootstrap.json', 'fan-source-binding.json',
                 'regdb-wens.der', 'regdb-sforshee.der', 'sspm-source.json',
                 'sspm-regression-tests.txt'}
    if any(job['artifact_sums'][name] != old['artifacts'][name] for name in unchanged):
        raise ValueError('trial changed protected cooling/calibration/DT/bootstrap/SSPM inputs')
    check_regdb_rebinding(load(artifacts / 'regdb-certificates.json'), old,
                          job['artifact_sums']['kernel.config'])
    if job['artifact_sums']['Image.gz'] == old['artifacts']['Image.gz']:
        raise ValueError('native trial image did not change')
    proof = load(artifacts / 'native-ppe-link-proof.json')
    if (proof.get('native-provider-full-kernel-link') is not True or
            proof.get('source-variant') != 'composed-common-swconfig' or
            proof.get('legacy-hnat-xt-wed-excluded') is not True or
            proof.get('host-stat-layout-version') != 1):
        raise ValueError('native trial link/ownership proof missing')
    if load(artifacts / 'eth-host-source.json')['source-variant'] != 'composed-common-swconfig':
        raise ValueError('reference API source cannot substitute for product source')
    config_text = (artifacts / 'kernel.config').read_text().splitlines()
    if any('CONFIG_MTK_PPE=' + state in config_text for state in ('y', 'm')):
        raise ValueError('older independent PPE driver must be unselected')
    report = load(artifacts / 'module-cohort.json')
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        with tarfile.open(artifacts / 'modules.tar.gz') as archive:
            archive.extractall(root, filter='data')
        actual = runpy.run_path(str(COMMON / 'tools/verify-cohort.py'))['verify'](
            artifacts / 'Module.symvers', root, '6.12.112')
        if actual != report:
            raise ValueError('independent module CRC closure differs')
    warnings = runpy.run_path(str(COMMON / 'tools/check-warnings.py'))['compare'](
        Path(job['log']).read_text(), load(REPO / 'qualification/kernel/compiler-warnings-v1.json'),
        'e5-250ma-swconfig')
    if not warnings['passed']:
        raise ValueError('new/increased native trial warnings')
    profile = profile_for(job)
    feature_api = runpy.run_path(str(COMMON / 'tools/feature-manifest.py'))
    features = feature_api['resolve'](load(COMMON / 'features/catalogue.json'), profile,
                                     feature_api['settings'](artifacts / 'kernel.config'), report)
    features.update({'catalogue-sha256': sha((COMMON / 'features/catalogue.json').read_bytes()),
                     'profile-sha256': sha(encoded(profile)),
                     'config-sha256': job['artifact_sums']['kernel.config'],
                     'module-cohort-sha256': job['artifact_sums']['module-cohort.json']})
    native = features['features']['native-ppe']
    if native['selection'] != 'selected' or native['state'] != 'built-in' or not native['configuration-requirements-met']:
        raise ValueError('native PPE trial feature is not complete and built in')
    contracts = ('hardware-identity', 'wireless-calibration', 'wireless-firmware')
    if any(features['board-contracts'][name] != old['features']['board-contracts'][name] for name in contracts):
        raise ValueError('native trial changed accepted per-unit/firmware consumer contract')
    if derived['actual-source-hashes'] != expected_sources(artifacts):
        raise ValueError('actual postcompiler native/SSPM source differs from pinned preparation')
    if derived['feature-firmware-inventory.json']['profile-sha256'] != sha(encoded(profile)):
        raise ValueError('native firmware inventory derived for another profile')
    identity = derived['kernel-identity.json']
    if (identity['bootstrap-sha256'] != old['artifacts']['bootstrap.cpio'] or
            identity['embedded-bootstrap-sha256'] != old['artifacts']['bootstrap.embedded.zst']):
        raise ValueError('native trial changed accepted bootstrap')
    # All admission checks above finish before writing derived publication files.
    additions = {'trial-profile.json': encoded(profile), 'trial-features.json': encoded(features),
                 'kernel-identity.json': encoded(identity),
                 'feature-firmware-inventory.json': encoded(derived['feature-firmware-inventory.json']),
                 'firmware-inventory.lock.json': (BASE / 'alpha-firmware-inventory.lock.json').read_bytes()}
    additions.update({name: base64.b64decode(value, validate=True)
                      for name, value in derived['base64-files'].items()})
    if set(derived['base64-files']) != {'kernel.notes', 'bootstrap.cpio', 'bootstrap.embedded.zst'}:
        raise ValueError('unexpected native ELF derivation payload')
    for name, raw in additions.items():
        if (artifacts / name).exists():
            raise ValueError('derived artifact already exists: ' + name)
        (artifacts / name).write_bytes(raw)
    memory = runpy.run_path(str(COMMON / 'reserved-memory/qualify.py'))['qualify'](artifacts)
    (artifacts / 'boot-memory.json').write_bytes(encoded(memory))
    packer = REPO / 'distribution/openwrt/targets/common/android_bootimg_v2.py'
    framing_api = runpy.run_path(str(packer))
    image = framing_api['pack']((artifacts / 'Image.gz').read_bytes(),
                               (artifacts / 'kernel-runtime-calibration.dtimg').read_bytes(),
                               'mt6890', 'bootopt=64S3,32N2,64N2', 0x40000000, 0x80000,
                               0x1000000, 0xf00000, 0x2f00000, 0x1f00000, 0x20000, 2048)
    ok, parsed, repacked = framing_api['reproduce'](image)
    if not ok or image != repacked or len(image) >= 33554432:
        raise ValueError('trial boot framing roundtrip/partition size failed')
    description_commit = subprocess.check_output(['git', '-C', str(REPO), 'rev-parse', 'HEAD'], text=True).strip()
    framing = {'version': 1, 'observed': 'Native PPE trial Image and unchanged runtime DT packed/parsed offline; no signing/deployment',
               'packer-source-sha256': sha(packer.read_bytes()), 'packer-source-commit': description_commit,
               'kernel-image-sha256': job['artifact_sums']['Image.gz'],
               'dt-image-sha256': job['artifact_sums']['kernel-runtime-calibration.dtimg'],
               'unsigned-container-sha256': sha(image), 'unsigned-bytes': len(image),
               'boot-partition-bytes': 33554432, 'page-bytes': 2048,
               'roundtrip-byte-identical': True,
               'kernel-and-dt-byte-identical': parsed['kernel'] == (artifacts / 'Image.gz').read_bytes() and parsed['dtb'] == (artifacts / 'kernel-runtime-calibration.dtimg').read_bytes(),
               'external-ramdisk-bytes': len(parsed['ramdisk']),
               'hardware-qualified': False, 'deployment-authorised': False}
    (artifacts / 'boot-framing.json').write_bytes(encoded(framing))
    archive, spec = job['archived'], job['spec']
    build = {'id': job['id'], 'source-commit': spec['source']['commit'],
             'source-tree': spec['source']['tree'], 'clean-source-worktree': True,
             'profile-sha256': spec['profile_sha256'], 'inputs': spec['inputs'],
             'recipe-sha256': spec['recipe_sha256'], 'worker': spec['env'],
             'worker-definition-sha256': spec['env_sha256'],
             'archive-host': archive['nas_host'], 'archive-path': archive['nas_path'],
             'archive-manifest-sha256': archive['manifest_sha256'],
             'capability-description-commit': description_commit,
             'capability-description-scope': 'Independent reproduced native PPE trial; Alpha.2 cooling, calibration, DT/bootstrap and mandatory SSPM correction retained'}
    observed = ['Two clean identical-input full native builds reproduce every compiler artifact',
                'Both native Ethernet host/core gates and actual-source sanitizer/mutation tests independently NAS-verified',
                'Actual composed product source, native FT/host/MED full link and ordered network/resource/MAC initcalls',
                'Every rebuilt module and versioned import independently recomputed',
                'Native ethtool cached MIB/MED diagnostics; no diagnostic clear-on-read duplication',
                'Legacy HNAT, XT FLOWOFFLOAD and WED excluded; software fallback and grant revocation qualified in source models']
    limits = ['No hardware acceleration, throughput, NAT, DSCP/ECN or lifecycle hardware qualification is inferred from software results',
              'SC-OWRT must assemble/sign a distinct image and re-run all eleven native runtime-image admission checks',
              'Approved hardware trial and controlled software/software-flowtable/native-PPE comparison remain required',
              'Initial IPv4 TCP scope only, one LAN MAC / one IP-mode cellular endpoint; DSA/VLAN/WED/IPv6 acceleration and extended protocols remain later work',
              'Complete native flowtable unbind/rebind required after grant revocation; unproven DMA stop retains allocations and exclusive reservation']
    binary = copy.deepcopy(load(BASE / 'cohorts/e5-runtime-1.json'))
    binary.update({'cohort-id': BINARY, 'build': build, 'artifacts': job['artifact_sums'].copy(),
                   'features': load(artifacts / 'features.json'),
                   'qualification': {'observed': observed, 'limits': limits,
                                     'compiler-warnings': warnings, 'hardware-qualified': False,
                                     'deployment-authorised': False}})
    binary['capabilities']['native-ppe'] = 'Native IPv4 TCP trial software-qualified; hardware unqualified'
    binary['profile']['source-composition'] += '; common native nftables PPE/MED/Ethernet host selected, mandatory checked SSPM correction retained'
    manifest = copy.deepcopy(old)
    manifest.update({'cohort-id': COHORT, 'build': build, 'features': features})
    manifest['profile']['source-composition'] = binary['profile']['source-composition']
    manifest['capabilities']['native-ppe'] = binary['capabilities']['native-ppe']
    manifest['capabilities']['compiled'].append('Common built-in native nftables IPv4 TCP Ethernet/cellular PPE, native MED consumer and standard ethtool diagnostics v1; no legacy owner')
    manifest['runtime-dependencies']['userspace-interfaces'] += native['userspace-interfaces']
    manifest['runtime-dependencies']['native-ppe'] = {'contract': 'features.features.native-ppe',
        'requirements': native['runtime-requirements'], 'hardware-trial-plan': 'qualification/kernel/E5-PPE-FIRST-TRIAL.md'}
    manifest['qualification']['observed'] = observed
    manifest['qualification']['limits'] = limits
    manifest['qualification']['compiler-warnings'] = warnings
    manifest['assembly'].update({'freeze-id': 'e5-native-ppe-trial-1', 'binary-source-cohort': BINARY,
        'binary-artifacts': binary['artifacts'], 'features-artifact': 'trial-features.json',
        'profile-artifact': 'trial-profile.json'})
    manifest['artifacts'] = {path.name: sha(path.read_bytes()) for path in sorted(artifacts.iterdir())
                             if path.is_file() and path.name != 'SHA256SUMS'}
    sums = ''.join(value + '  ' + name + '\n' for name, value in sorted(manifest['artifacts'].items())).encode()
    (artifacts / 'SHA256SUMS').write_bytes(sums)
    manifest['artifacts']['SHA256SUMS'] = sha(sums)
    checker = runpy.run_path(str(COMMON / 'tools/verify-artifacts.py'))['verify']
    checker(binary, artifacts)
    checker(manifest, artifacts, True, 'platform-alpha')
    output.write_bytes(encoded(manifest))
    binaryoutput.write_bytes(encoded(binary))
    profileoutput.write_bytes(encoded(profile))
    return {'version': 1, 'cohort-id': COHORT, 'source-cohort': BINARY,
            'original-job': job['id'], 'reproduction-job': repro['id'],
            'native-artifacts-byte-identical': len(job['artifact_sums']),
            'derived-elf-source-evidence-identical': True,
            'unchanged-alpha-artifacts': sorted(unchanged),
            'module-count': report['module_count'],
            'crc-imports': report['versioned_imports_matching'],
            'compiler-warnings': warnings, 'software-assembly-admitted': True,
            'hardware-qualified': False, 'deployment-authorised': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('job', 'reproduction-job', 'artifacts', 'reproduction-artifacts',
                 'derived', 'reproduction-derived', 'manifest', 'binary-manifest', 'profile', 'evidence'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    if args.evidence.exists():
        raise ValueError('publication evidence exists')
    result = publish(args.job, args.reproduction_job, args.artifacts,
                     args.reproduction_artifacts, args.derived, args.reproduction_derived,
                     args.manifest, args.binary_manifest, args.profile)
    args.evidence.write_bytes(encoded(result))
    print(COHORT, result['native-artifacts-byte-identical'], 'compiler artifacts reproduced; no hardware acceptance')
