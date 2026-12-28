#!/usr/bin/env python3
"""Write the image manifest for one distribution build (ADR-0015 decision 7).

Reads an extracted root filesystem, the OpenWrt output directory, the admitted kernel
cohort and the device profile. Records the distribution version, source and feed locks,
cohort identity, every installed package with version and APK SHA-256, the device,
features and fragments, board overlay files, firmware files and artifact hashes.

It also enforces two invariants and exits 1 if either fails:
- every kernel module in the image is byte-identical to a module of the cohort;
- every installed package has exactly one built APK.
"""
import argparse
import hashlib
import json
import sys
import tomllib
from pathlib import Path


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def installed(rootfs):
    """Packages from apk's installed database (P: name, V: version)."""
    rows, cur = [], {}
    db = rootfs / 'lib/apk/db/installed'
    for line in db.read_text().splitlines() + ['']:
        if not line:
            if cur:
                rows.append(cur)
            cur = {}
        elif line[1:2] == ':' and line[0] in 'PV':
            cur[line[0]] = line[2:]
    return sorted((r['P'], r['V']) for r in rows if 'P' in r)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rootfs', type=Path, required=True)
    p.add_argument('--bin', type=Path, required=True, help='OpenWrt bin/ directory')
    p.add_argument('--cohort', type=Path, required=True)
    p.add_argument('--admission', type=Path, required=True)
    p.add_argument('--product', type=Path, required=True, help='source root (distribution/, devices/)')
    p.add_argument('--device-profile', required=True)
    p.add_argument('--artifacts', type=Path, nargs='+', required=True)
    p.add_argument('--hardware', type=Path, help='hardware-capabilities.py report')
    p.add_argument('--firmware-admission', type=Path, help='check-firmware-image.py report')
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    findings = []

    profile = tomllib.loads((a.product / a.device_profile).read_text())
    cohort = json.loads((a.cohort / 'module-cohort.json').read_text())
    cohort_sha = {m['sha256']: m['path'] for m in cohort['modules']}
    release = cohort['kernel_release']

    modules = []
    for ko in sorted((a.rootfs / 'lib/modules').rglob('*.ko')):
        digest = sha(ko)
        source = cohort_sha.get(digest)
        if source is None:
            findings.append(f'{ko.relative_to(a.rootfs)} is not a cohort module')
        modules.append({'path': str(ko.relative_to(a.rootfs)), 'sha256': digest, 'cohort_path': source})

    apks = {}
    for f in a.bin.rglob('*.apk'):
        apks.setdefault(f.name, []).append(f)
    packages = []
    for name, version in installed(a.rootfs):
        hits = apks.get(f'{name}-{version}.apk', [])
        if len(hits) != 1:
            findings.append(f'{name} {version}: {len(hits)} built APKs')
        packages.append({'name': name, 'version': version,
                         'apk_sha256': sha(hits[0]) if len(hits) == 1 else None,
                         'repository': str(hits[0].parent.relative_to(a.bin)) if len(hits) == 1 else None})

    fw_root = a.rootfs / 'lib/firmware'
    firmware = [{'path': str(f.relative_to(a.rootfs)), 'sha256': sha(f)}
                for f in sorted(fw_root.rglob('*')) if f.is_file()] if fw_root.exists() else []
    target = profile['target']
    roots = [a.product / 'distribution/openwrt/targets' / target / 'base-files',
             a.product / profile['board_overlay']]
    overlay = []
    for root in roots:
        for f in sorted(root.rglob('*')):
            if f.is_file():
                rel = f.relative_to(root)
                installed_file = a.rootfs / rel
                overlay.append({'path': str(rel), 'sha256': sha(f),
                                'in_image': installed_file.is_file() and sha(installed_file) == sha(f)})
    for row in overlay:
        if not row['in_image']:
            findings.append(f'board overlay file {row["path"]} missing or changed in image')
    frag_dir = a.product / 'distribution/openwrt'
    fragments = {str(f.relative_to(frag_dir)): sha(f) for f in
                 [frag_dir / 'common-config/base.config', frag_dir / 'common-config/luci.config']
                 + [frag_dir / 'feature-config' / f'{x}.config' for x in profile['features']]}
    release_file = (a.rootfs / 'etc/openwrt_release').read_text()
    # Firmware each selected kernel feature requires (SC-KERNEL record), with pinned hashes.
    cm = json.loads((a.product / profile['kernel_cohort_manifest']).read_text())
    fmap = json.loads((a.product / 'distribution/openwrt/feature-map.json').read_text())['features']
    wanted = {k for f in profile['features'] for k in fmap.get(f, [])}
    # The cohort lists the signed regulatory pair under wireless-stack even for
    # cfg80211-only drivers. Check its files independently of module selection.
    if any(pkg['name'] == 'wireless-regdb-signed' for pkg in packages):
        wanted.add('wireless-stack')
    pins = {}
    for v in cm.get('runtime-dependencies', {}).values():
        if isinstance(v, dict) and isinstance(v.get('files'), dict):
            pins.update(v['files'])
    # Contract v3 pins the wireless payloads in the board contract (firmware and regdb pair).
    wf = cm.get('features', {}).get('board-contracts', {}).get('wireless-firmware', {})
    for key in ('files', 'regulatory-files'):
        pins.update(wf.get(key) or {})
    firmware_required = []
    for k in sorted(wanted):
        for name in cm.get('features', {}).get('features', {}).get(k, {}).get('firmware', []):
            f = a.rootfs / 'lib/firmware' / name
            got = sha(f) if f.is_file() else None
            ok = got is not None and (name not in pins or pins[name] == got)
            firmware_required.append({'feature': k, 'file': name, 'sha256': got, 'pinned': pins.get(name), 'ok': ok})
            if not ok:
                findings.append(f'firmware {name} for {k}: ' + ('missing' if got is None else 'hash differs from the cohort pin'))
    runtime = []
    name = profile.get('modem_runtime')
    if name:
        prov = a.product / 'distribution/openwrt/feed/modem-runtime' / name / 'PROVENANCE.json'
        installed_pkg = [x for x in packages if x['name'] == name]
        if len(installed_pkg) != 1:
            findings.append(f'modem runtime {name} selected by the profile is not installed')
        runtime.append({'package': name, 'installed': installed_pkg[0] if installed_pkg else None,
                        'provenance': str(prov.relative_to(a.product)), 'provenance_sha256': sha(prov),
                        'licence': json.loads(prov.read_text()).get('licence'),
                        'storage': 'private NAS only'})

    manifest = {
        'schema': 1,
        'distribution': {'name': 'SuperConsole common OpenWrt', 'base': profile['distribution'],
                         'openwrt_release': release_file,
                         'source_lock_sha256': sha(frag_dir / 'source-lock.json'),
                         'feeds_lock_sha256': sha(frag_dir / 'feeds-lock.json')},
        'kernel_cohort': {'id': profile['kernel_cohort'], 'kernel_release': release,
                          'image_sha256': sha(a.cohort / 'Image.gz'),
                          'config_sha256': sha(a.cohort / 'kernel.config'),
                          'symvers_sha256': cohort['symvers_sha256'],
                          'admission_sha256': sha(a.admission),
                          'modules_in_image': modules},
        'device': {'profile': a.device_profile, 'profile_sha256': sha(a.product / a.device_profile),
                   'target': target, 'openwrt_device': profile['openwrt_device'],
                   'package_arch': profile['package_arch'], 'features': profile['features'],
                   'config_fragments': fragments},
        'hardware_capabilities': json.loads(a.hardware.read_text()) if a.hardware else None,
        'board_overlay': overlay,
        'packages': packages,
        'firmware': firmware,
        'firmware_required': firmware_required,
        'vendor_runtime': runtime,
        'private': bool(runtime),
        'artifacts': {f.name: sha(f) for f in a.artifacts},
        'boot_container': (lambda r: {'admission_sha256': sha(a.firmware_admission), 'boot_unsigned_sha256': r['boot']['sha256'],
                                      **{k + '_sha256': r[k]['sha256'] for k in ('ubi', 'emmc') if k in r},
                                      'signed': False,
                                      'findings': r['findings']})(json.loads(a.firmware_admission.read_text()))
                          if a.firmware_admission else None,
        'qualification': {'software': 'distribution build checks only', 'hardware': 'not performed',
                          'bootable_on_device': False, 'deployment_authorised': False},
        'rollback': 'not established (board writer and A/B policy pending)',
        'findings': findings,
    }
    a.output.write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    print(f'{len(packages)} packages, {len(modules)} modules, {len(firmware)} firmware files, '
          f'{len(findings)} findings')
    sys.exit(1 if findings else 0)


if __name__ == '__main__':
    main()
