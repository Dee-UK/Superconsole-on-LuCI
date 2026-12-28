#!/usr/bin/env python3
"""Prepare independent DSA firmware-input metadata from frozen compiler bytes."""
import copy
import argparse
import base64
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess

BASE = Path(__file__).resolve().parents[1]
COMMON = BASE.parent / 'common'
REPO = BASE.parents[2]
COHORT = 'e5-6.12.112-sc-dsa-trial.1'
BINARY = 'e5-6.12.112-sc-dsa.5'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
load = lambda path: json.loads(path.read_text())
encoded = lambda value: (json.dumps(value, indent=2) + '\n').encode()


def profile_for(job):
    lock = load(BASE / 'dsa-trial-origin.lock.json')
    for name, expected in lock['tracked-inputs'].items():
        if sha((REPO / name).read_bytes()) != expected:
            raise ValueError('DSA trial metadata input differs: ' + name)
    frozen = load(COMMON / 'features/profiles/e5-platform-alpha-2.json')
    profile = copy.deepcopy(load(COMMON / 'features/profiles/e5-250ma.json'))
    for name in ('hardware-identity', 'wireless-calibration', 'wireless-firmware', 'alpha-freeze'):
        profile['board-contracts'][name] = copy.deepcopy(frozen['board-contracts'][name])
    profile['features']['ethernet-switch'].update({'implementation': 'dsa-mt7530',
        'reason': 'Independent native DSA hardware trial; maintained swconfig and frozen Alpha/PPE inputs unchanged'})
    switch = load(BASE / 'cohorts/e5-dsa-5.json')['runtime-dependencies']['switching-contract']
    profile['board-contracts']['ethernet-switching'] = copy.deepcopy(switch)
    profile['board-contracts']['ethernet-switching']['native-topology'] = {
        'version': 1, 'conduit-interface': 'eth1'}
    identity = profile['board-contracts']['hardware-identity']
    identity.update({'version': 2, 'native-interface-roles': {'version': 1,
        'physical': {'eth0': {'kind': 'mac', 'provisioned-role': 'eth0'},
                     'lan1': {'kind': 'dsa-user', 'conduit': 'eth1', 'provisioned-role': 'eth1'}},
        'conduits': {'eth1': {'physical': False, 'provisioned-role': 'eth1'}}},
        'ethernet-nodes': ['/ethernet@15100000/mac@0',
            '/ethernet@15100000/mdio-bus/switch@1f/ethernet-ports/port@0'],
        'mac-nodes': ['/ethernet@15100000/mac@0', '/ethernet@15100000/mac@1'],
        'userspace-consumers': 'Native OpenWrt UCI/netifd: preserve each explicit unit allocation; apply the switch-side allocation to lan1 and its related nonphysical eth1 conduit. Bridge lan1, never the conduit. Existing swconfig network configuration requires an explicitly approved native migration; no automatic reset or guessed MAC offsets.',
        'kernel-consumers': 'Qualified native per-MAC DT/NVMEM consumers retained. DSA user address can inherit the conduit at creation; this trial explicitly provisions the user port through native OpenWrt UCI. Per-port NVMEM failure qualification is not selected; no per-unit addresses in generic artifacts.'})
    profile['board-contracts']['alpha-freeze'].update({'cohort-id': COHORT,
        'baseline-source': job['spec']['source']['commit'], 'binary-source-cohort': BINARY,
        'scope': 'Independent DSA firmware-input trial; frozen Alpha.2/PPE and maintained swconfig are unchanged'})
    return profile


def expected_sources(artifacts):
    result = {row['path']: row['after'] for row in load(artifacts / 'dsa-source.json')['changes']}
    for name, row in load(artifacts / 'sspm-source.json')['files'].items():
        result['drivers/misc/mediatek/sspm/v2/' + name] = row['after']
    return result


def publish(jobpath, repropath, baseline, original, reproduction, origin, output, manifest, profilepath, evidence):
    if any(path.exists() for path in (output, manifest, profilepath, evidence)):
        raise ValueError('publication output exists')
    binary = load(BASE / 'cohorts/e5-dsa-5.json')
    alpha = load(BASE / 'cohorts/e5-alpha-2.json')
    verify = runpy.run_path(str(BASE / 'tools/publish-sspm-alpha.py'))['verify_job']
    comparable = runpy.run_path(str(BASE / 'tools/publish-ppe-trial.py'))['comparable_spec']
    checker = runpy.run_path(str(COMMON / 'tools/verify-artifacts.py'))['verify']
    checker(binary, baseline)
    job, repro = verify(jobpath, original), verify(repropath, reproduction)
    origin_lock = load(BASE / 'dsa-trial-origin.lock.json')
    if (job['id'] != binary['build']['id'] or job['id'] != origin_lock['original-job'] or
            repro['id'] != origin_lock['reproduction-job'] or job['id'] == repro['id'] or
            comparable(job['spec']) != comparable(repro['spec']) or
            job['artifact_sums'] != repro['artifact_sums'] or
            any(binary['artifacts'].get(n) != value for n, value in job['artifact_sums'].items())):
        raise ValueError('frozen DSA.5 native compiler reproduction differs')
    if job['target'] != 'e5-250ma' or job['kind'] != 'sspm-dsa':
        raise ValueError('native DSA source identity differs')
    profile = profile_for(job)
    derive = runpy.run_path(str(BASE / 'tools/derive-ppe-trial.py'))['derive']
    derived = derive(origin, profile, expected_sources(original))
    if derived['kernel-identity.json']['kernel-image-sha256'] != binary['artifacts']['Image.gz']:
        raise ValueError('native ELF/bootstrap belongs to another image')
    if derived['kernel-identity.json']['vmlinux-sha256'] != origin_lock['native-origin']['vmlinux-sha256']:
        raise ValueError('preserved native ELF differs from replay input')
    rebind = runpy.run_path(str(BASE / 'tools/publish-ppe-trial.py'))['check_regdb_rebinding']
    rebind(load(original / 'regdb-certificates.json'), alpha, binary['artifacts']['kernel.config'])
    feature_api = runpy.run_path(str(COMMON / 'tools/feature-manifest.py'))
    features = feature_api['resolve'](load(COMMON / 'features/catalogue.json'), profile,
        feature_api['settings'](original / 'kernel.config'), load(original / 'module-cohort.json'))
    features.update({'catalogue-sha256': sha((COMMON / 'features/catalogue.json').read_bytes()),
        'profile-sha256': sha(encoded(profile)), 'config-sha256': binary['artifacts']['kernel.config'],
        'module-cohort-sha256': binary['artifacts']['module-cohort.json']})
    switch = features['features']['ethernet-switch']
    if (switch['selection'] != 'selected' or switch['implementation'] != 'dsa-mt7530' or
            switch['configuration-requirements-met'] is not True):
        raise ValueError('native DSA selection incomplete')
    assembly_api = runpy.run_path(str(COMMON / 'tools/assembly-contract.py'))
    feature_checks = assembly_api['feature_runtime']({'features': features})
    # Preserve every accepted compiler/DT/source receipt exactly; publication adds
    # only source-derived assembly metadata and the explicit runtime obligations.
    output.mkdir()
    for name in binary['artifacts']:
        if name != 'SHA256SUMS':
            shutil.copyfile(baseline / name, output / name)
    additions = {'trial-profile.json': encoded(profile), 'trial-features.json': encoded(features),
        'kernel-identity.json': encoded(derived['kernel-identity.json']),
        'feature-firmware-inventory.json': encoded(derived['feature-firmware-inventory.json']),
        'firmware-inventory.lock.json': (BASE / 'alpha-firmware-inventory.lock.json').read_bytes()}
    if set(derived['base64-files']) != {'kernel.notes', 'bootstrap.cpio', 'bootstrap.embedded.zst'}:
        raise ValueError('unexpected ELF/bootstrap derivation')
    additions.update({name: base64.b64decode(value, validate=True) for name, value in derived['base64-files'].items()})
    for name, raw in additions.items():
        if (output / name).exists():
            raise ValueError('assembly derivation overwrites native artifact')
        (output / name).write_bytes(raw)
    memory = runpy.run_path(str(COMMON / 'reserved-memory/qualify.py'))['qualify'](output)
    if memory != load(baseline / 'boot-memory.json'):
        raise ValueError('independent DSA memory proof differs')
    packer = REPO / 'distribution/openwrt/targets/common/android_bootimg_v2.py'
    pack = runpy.run_path(str(packer))
    image = pack['pack']((output / 'Image.gz').read_bytes(), (output / 'kernel-runtime-calibration.dtimg').read_bytes(),
        'mt6890', 'bootopt=64S3,32N2,64N2', 0x40000000, 0x80000, 0x1000000, 0xf00000, 0x2f00000, 0x1f00000, 0x20000, 2048)
    ok, parsed, repacked = pack['reproduce'](image)
    if (not ok or image != repacked or len(image) >= 33554432 or
            parsed['kernel'] != (output / 'Image.gz').read_bytes() or
            parsed['dtb'] != (output / 'kernel-runtime-calibration.dtimg').read_bytes() or parsed['ramdisk']):
        raise ValueError('DSA native boot framing differs')
    commit = subprocess.check_output(['git', '-C', str(REPO), 'rev-parse', 'HEAD'], text=True).strip()
    framing = {'version': 1, 'observed': 'Frozen DSA.5 Image/DT packed and independently parsed offline; no signing/deployment',
        'packer-source-sha256': sha(packer.read_bytes()), 'packer-source-commit': commit,
        'kernel-image-sha256': binary['artifacts']['Image.gz'],
        'dt-image-sha256': binary['artifacts']['kernel-runtime-calibration.dtimg'],
        'unsigned-container-sha256': sha(image), 'unsigned-bytes': len(image), 'boot-partition-bytes': 33554432,
        'page-bytes': 2048, 'roundtrip-byte-identical': True, 'kernel-and-dt-byte-identical': True,
        'external-ramdisk-bytes': 0, 'hardware-qualified': False, 'deployment-authorised': False}
    (output / 'boot-framing.json').write_bytes(encoded(framing))
    result = copy.deepcopy(alpha)
    result.update({'cohort-id': COHORT, 'build': copy.deepcopy(binary['build']),
        'profile': copy.deepcopy(binary['profile']), 'device-tree': copy.deepcopy(binary['device-tree']),
        'features': features, 'capabilities': copy.deepcopy(binary['capabilities'])})
    result['build'].update({'capability-description-commit': commit,
        'capability-description-scope': 'Independent firmware-input derivation from frozen DSA.5; no native compiler payload changes',
        'assembly-derivation-input': origin_lock['native-origin'],
        'assembly-derivation-lock-sha256': sha((BASE / 'dsa-trial-origin.lock.json').read_bytes()),
        'native-ELF-source-derivation': 'Original retained 7a29 read-only source/ELF/bootstrap; second native archive reproduces all 49 compiler artifacts, including exact Image and System.map. No second-ELF observation claimed.'})
    result['runtime-dependencies']['userspace-interfaces'] = binary['runtime-dependencies']['userspace-interfaces']
    result['runtime-dependencies']['switching-contract'] = profile['board-contracts']['ethernet-switching']
    result['runtime-dependencies']['native-network-roles'] = profile['board-contracts']['hardware-identity']['native-interface-roles']
    result['qualification']['observed'] = [
        'Historical two clean identical-input DSA.5 full native builds reproduce all 49 compiler artifacts',
        'All frozen DSA.5 compiler/DT/config/58-module/3247-CRC bytes retained; source and native ELF/bootstrap read-only derivation verified',
        'Actual firmware source closure, signed regulatory trust, native framing and common SSPM boot memory verified',
        'Assembly v3 requires independent native DSA topology/physical identity evidence and six hashed native consumer roles']
    result['qualification']['limits'] = [
        'Kernel-input software admission only; no native runtime-image v2 or hardware switch qualification is claimed',
        'SC-OWRT must explicitly consume hardware identity v2 and assembly v3, implement/run all thirteen native image checks, assemble/sign a distinct candidate',
        'No Alpha/PPE/DSA.5 payload or maintained swconfig baseline is replaced; native PPE remains unselected in this DSA-only trial',
        'Existing network/provisioning migration and all device operations need explicit hardware/configuration approval']
    result['qualification']['compiler-warnings'] = binary['qualification']['compiler-warnings']
    a = result['assembly']; a.update({'version': 3, 'freeze-id': 'e5-native-dsa-trial-1', 'binary-source-cohort': BINARY,
        'binary-artifacts': binary['artifacts'], 'features-artifact': 'trial-features.json', 'profile-artifact': 'trial-profile.json',
        'feature-runtime-checks': feature_checks,
        'required-runtime-checks': sorted(assembly_api['REQUIRED_CHECKS'] | assembly_api['DSA_CHECKS'])})
    a['consumer-contracts'] = {name: assembly_api['canonical'](features['board-contracts'][name])
        for name in ('hardware-identity', 'wireless-calibration', 'wireless-firmware')}
    a['consumer-contracts']['ethernet-switch'] = assembly_api['canonical'](assembly_api['switch_consumer_contract'](result))
    result['artifacts'] = {p.name: sha(p.read_bytes()) for p in sorted(output.iterdir())}
    if any(result['artifacts'].get(name) != value for name, value in binary['artifacts'].items()):
        raise ValueError('frozen DSA native origin changed')
    sums = ''.join(value + '  ' + name + '\n' for name, value in sorted(result['artifacts'].items())).encode()
    (output / 'SHA256SUMS').write_bytes(sums); result['artifacts']['SHA256SUMS'] = sha(sums)
    checker(result, output, True, 'platform-alpha')
    manifest.write_bytes(encoded(result)); profilepath.write_bytes(encoded(profile))
    receipt = {'version': 1, 'cohort-id': COHORT, 'binary-source': BINARY,
        'native-artifacts-retained': len(binary['artifacts']), 'compiler-artifacts-reproduced': len(job['artifact_sums']),
        'published-artifacts': len(result['artifacts']), 'native-runtime-checks-required': 13,
        'native-consumer-file-roles-required': 6, 'firmware-kernel-input-admitted': True,
        'runtime-image-admitted': False, 'hardware-qualified': False, 'deployment-authorised': False}
    evidence.write_bytes(encoded(receipt))
    return receipt


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('job', 'reproduction-job', 'baseline', 'original', 'reproduction', 'origin', 'output', 'manifest', 'profile', 'evidence'):
        p.add_argument('--' + name, type=Path, required=True)
    a = p.parse_args()
    print(json.dumps(publish(a.job, a.reproduction_job, a.baseline, a.original, a.reproduction,
                             a.origin, a.output, a.manifest, a.profile, a.evidence)))
