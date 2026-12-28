#!/usr/bin/env python3
"""Validate a v1 kernel cohort and local artifact hashes; never install artifacts."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import struct

REQUIRED = {'contract-version', 'cohort-id', 'integration-scope', 'build', 'profile',
            'kernel-release', 'artifacts', 'device-tree', 'boot', 'storage',
            'runtime-dependencies', 'capabilities', 'qualification'}
PAYLOADS = {'Image.gz', 'kernel.config', 'kernel.release', 'Module.symvers',
            'modules.tar.gz', 'module-cohort.json', 'modules.order',
            'modules.builtin', 'modules.builtin.modinfo'}

def digest(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value) is not None

def target(m, firmware, requested):
    if not isinstance(m, dict) or not isinstance(m.get('qualification'), dict):
        raise ValueError('missing qualification contract')
    published = m['qualification'].get('published-target', 'release')
    if published not in ('release', 'platform-alpha'):
        raise ValueError('unknown published qualification target')
    # Structural checks can read the published scope. Actual firmware consumers
    # still request full release by default and must explicitly opt into Alpha.
    selected = requested if requested is not None else ('release' if firmware else published)
    if selected not in ('release', 'platform-alpha'):
        raise ValueError("unknown qualification target")
    if published == 'platform-alpha' and selected != 'platform-alpha':
        raise ValueError('cohort is published only for Platform Alpha software assembly')
    return selected


def validate(m, firmware=False, qualification_target=None):
    qualification_target = target(m, firmware, qualification_target)
    if qualification_target == "platform-alpha":
        declaration = m.get("qualification", {}).get("targets", {}).get("platform-alpha", {})
        if declaration.get("scope") != "software-assembly" or declaration.get("deployment-authorised") is not False:
            raise ValueError("Platform Alpha software scope not explicitly declared")
    extra = {'features'} if m.get('contract-version') in (2, 3) else set()
    if m.get('contract-version') == 3: extra.add('assembly')
    if not isinstance(m, dict) or set(m) != REQUIRED | extra:
        raise ValueError('invalid contract fields')
    if type(m['contract-version']) is not int or m['contract-version'] not in (1, 2, 3):
        raise ValueError('unsupported contract version')
    for key in ('cohort-id', 'kernel-release'):
        if not isinstance(m[key], str) or not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9._+-]*', m[key]):
            raise ValueError('invalid identity: ' + key)
    if m['integration-scope'] not in ('module-packaging', 'firmware-assembly'):
        raise ValueError('invalid integration scope')
    if not isinstance(m['artifacts'], dict) or not PAYLOADS <= m['artifacts'].keys():
        raise ValueError('incomplete cohort')
    for name, sha in m['artifacts'].items():
        if not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9._+-]*', name) or not digest(sha):
            raise ValueError('invalid artifact name or hash')
    for key in ('build', 'profile', 'device-tree', 'boot', 'storage',
                'runtime-dependencies', 'capabilities', 'qualification'):
        if not isinstance(m[key], dict) or not m[key]:
            raise ValueError('missing contract section: ' + key)
    if m['contract-version'] in (2, 3):
        f = m['features']
        if not isinstance(f, dict) or not f.get('features'):
            raise ValueError('missing feature manifest')
        switch = f['features'].get('ethernet-switch', {})
        if ((firmware or m['integration-scope'] == 'firmware-assembly') and
                switch.get('selection') == 'selected' and switch.get('implementation') == 'dsa-mt7530' and
                m['contract-version'] != 3):
            raise ValueError('native DSA firmware input requires cohort v3 runtime admission')
        if type(f.get('schema')) is not int or f['schema'] not in (1, 2, 3):
            raise ValueError('unsupported feature manifest schema')
        if f.get('config-sha256') != m['artifacts']['kernel.config'] or f.get('module-cohort-sha256') != m['artifacts']['module-cohort.json']:
            raise ValueError('feature evidence from another cohort')
        if f.get('device') != m['profile']['device'] or f.get('soc') != m['profile']['soc']:
            raise ValueError('feature device or SoC differs')
        if f.get('kernel-release') != m['kernel-release']:
            raise ValueError('feature release differs')
        calibration = f.get('board-contracts', {}).get('wireless-calibration')
        if calibration is not None:
            checker = runpy.run_path(str(Path(__file__).resolve().parents[1]/'wireless/calibration.py'))['validate']
            checker(calibration, resolved=True)
            if not {'wireless-calibration-source.json', 'wireless-calibration-dt.json'} <= m['artifacts'].keys():
                raise ValueError('missing wireless calibration source/DT receipts')
            if (firmware or m['integration-scope']=='firmware-assembly') and (
                    not calibration['configuration-requirements-met'] or
                    (m['contract-version'] < 3 and not calibration['software-integration-complete'])):
                raise ValueError('per-unit wireless calibration integration unresolved')
        for row in f['features'].values():
            if row.get('state') not in ('built-in','modular','built-in-and-modular','partial','not-selected','unsupported'):
                raise ValueError('invalid feature state')
            for key in ('components','required-modules','firmware','firmware-inventory-complete','configuration-requirements-met'):
                if key not in row:raise ValueError('incomplete feature requirements')
            if 'selection-symbols' in row:
                symbols=row['selection-symbols']
                if not isinstance(symbols,list) or not symbols or any(not isinstance(v,str) or v not in {r['symbol'] for r in row['components']} for v in symbols) or len(set(symbols))!=len(symbols):
                    raise ValueError('invalid feature selection symbols')
            if 'available-implementations' in row:
                options = row['available-implementations']
                if f['schema'] < 3 or not isinstance(options, list) or not options or any(not isinstance(v, str) or not re.fullmatch('[a-z][a-z0-9-]*', v) for v in options) or len(set(options)) != len(options):
                    raise ValueError('invalid feature implementation options')
                if any(k not in row for k in ('implementation', 'preferred-implementation')) or row['preferred-implementation'] not in [None, *options]:
                    raise ValueError('invalid feature implementation description')
                if row['selection'] in ('selected', 'pending'):
                    if row['implementation'] not in options:raise ValueError('feature implementation not selected explicitly')
                elif row['implementation'] is not None:raise ValueError('unselected feature names implementation')
        checked = list(f['features'].values())
        if qualification_target == 'platform-alpha':
            # Optionality must be explicit; missing metadata remains required.
            if any(type(r.get('alpha-required', True)) is not bool for r in checked):
                raise ValueError('invalid Alpha feature classification')
            checked = [r for r in checked if r.get('alpha-required', True)]
        if (firmware or m['integration-scope']=='firmware-assembly') and any(r['selection']=='pending' or (r['selection'] in ('selected','not-selected') and not r['configuration-requirements-met']) or (r['selection']=='selected' and not r['firmware-inventory-complete']) for r in checked):
            raise ValueError('feature requirements unresolved')
        identity_feature = f['features'].get('mac-provisioning', {})
        if m['contract-version'] < 3 and (firmware or m['integration-scope']=='firmware-assembly') and identity_feature.get('selection') == 'selected':
            identity = f.get('board-contracts', {}).get('hardware-identity', {})
            if type(identity.get('version')) is not int or identity['version'] != 1 or identity.get('software-provisioning-complete') is not True:
                raise ValueError('stable physical interface identity unresolved')
    b = m['build']
    if not re.fullmatch('[0-9a-f]{40}', b.get('source-commit', '')):
        raise ValueError('missing source commit')
    if not digest(b.get('archive-manifest-sha256')) or not digest(b.get('profile-sha256')):
        raise ValueError('missing archive/profile identity')
    if not b.get('inputs') or any(not digest(i.get('sha256')) for i in b['inputs']):
        raise ValueError('missing source inputs')
    if firmware or m['integration-scope'] == 'firmware-assembly':
        if m['integration-scope'] != 'firmware-assembly':
            raise ValueError('cohort is not released for firmware assembly')
        dt = m['device-tree'].get('artifacts', [])
        if not dt or any(p not in m['artifacts'] for p in dt):
            raise ValueError('missing device-tree artifacts')
        for section in ('boot', 'storage', 'runtime-dependencies'):
            if m[section].get('complete') is not True:
                raise ValueError('unresolved ' + section)
    if m['contract-version'] == 3:
        runpy.run_path(str(Path(__file__).with_name('assembly-contract.py')))['validate'](m)
    return m

def verify_unversioned_origin(m,report,root):
    lines=(root/'kernel.config').read_text().splitlines()
    disabled='# CONFIG_MODVERSIONS is not set' in lines or 'CONFIG_MODVERSIONS=n' in lines
    mode=report.get('verification_mode')
    if not disabled and mode is None:return  # Historical versioned reports remain readable.
    if not disabled or 'CONFIG_MODVERSIONS=y' in lines or mode!='unversioned-exact-build-origin' or type(report.get('module-verification-version')) is not int or report.get('module-verification-version')!=2:
        raise ValueError('unversioned module origin verification required')
    origin=report.get('origin',{})
    if not isinstance(origin,dict):raise ValueError('missing module build origin')
    artifact=origin.get('artifact');image=origin.get('kernel_image_artifact')
    if artifact not in m['artifacts'] or image not in m['artifacts'] or origin.get('sha256')!=m['artifacts'][artifact]:
        raise ValueError('module origin artifact differs')
    record=json.loads((root/artifact).read_text())
    fields={'schema','build-id','source-commit','archive-manifest-sha256','kernel-config-sha256','symvers-sha256','kernel-image-sha256','modules'}
    if not isinstance(record,dict) or set(record)!=fields or type(record['schema']) is not int or record['schema']!=1:
        raise ValueError('invalid module origin record')
    for source,key in [('build-id','build_id'),('source-commit','source_commit'),('archive-manifest-sha256','archive_manifest_sha256')]:
        if record[source]!=origin.get(key):raise ValueError('module report compilation origin differs')
    for field,actual in [('kernel-config-sha256',m['artifacts']['kernel.config']),('symvers-sha256',m['artifacts']['Module.symvers']),('kernel-image-sha256',m['artifacts'][image])]:
        if record.get(field)!=actual:raise ValueError('module origin kernel identity differs')
    if origin.get('kernel_config_sha256')!=record['kernel-config-sha256'] or origin.get('kernel_image_sha256')!=record['kernel-image-sha256']:
        raise ValueError('module report kernel origin differs')
    compilation=m['build'].get('compilation-origin',{})
    for source,key in [('build-id','id'),('source-commit','source-commit'),('archive-manifest-sha256','archive-manifest-sha256')]:
        if not record.get(source) or record[source]!=compilation.get(key):raise ValueError('module compilation origin differs')
    rows=report.get('modules',[])
    if record.get('modules')!={r['path']:r['sha256'] for r in rows} or len(rows)!=report.get('module_count'):
        raise ValueError('module origin inventory differs')
    if report.get('versioned_imports_matching')!=0 or any(r.get('versioned_imports')!=0 for r in rows):
        raise ValueError('unversioned cohort claims symbol CRC validation')


def check_wireless_calibration(m, root, contract):
    common = Path(__file__).resolve().parents[1]
    check = runpy.run_path(str(common/'wireless/calibration.py'))['verify_nodes']
    properties = runpy.run_path(str(common/'tools/fdt.py'))['properties']
    source = json.loads((root/'wireless-calibration-source.json').read_text())
    lock = json.loads((common/'wireless/source.lock.json').read_text())
    soc = m['profile']['soc']
    if (soc not in lock['sources'] or type(source.get('version')) is not int or source['version'] != 1 or source.get('soc') != soc or
            source.get('property') != contract['property'] or
            source.get('files') != lock['sources'].get(soc)):
        raise ValueError('wireless calibration source identity differs')
    receipt = json.loads((root/'wireless-calibration-dt.json').read_text())
    profile_contract = {k: v for k, v in contract.items() if k not in
                        ('required-config', 'observed-config', 'configuration-requirements-met')}
    expected = hashlib.sha256(json.dumps(profile_contract, sort_keys=True).encode()).hexdigest()
    names = m['device-tree'].get('artifacts', [])
    if (type(receipt.get('version')) is not int or receipt['version'] != 1 or receipt.get('contract-sha256') != expected or
            receipt.get('embedded-unit-addresses-and-radio-eeprom') is not False or
            not names or any(name not in m['artifacts'] for name in names) or
            receipt.get('artifacts') != {name: m['artifacts'][name] for name in names}):
        raise ValueError('wireless calibration final DT receipt differs')
    dtbs = [name for name in names if name.endswith('.dtb')]
    if len(dtbs) != 1 or any(not name.endswith(('.dtb', '.dtimg')) for name in names):
        raise ValueError('wireless calibration requires one unambiguous board DT')
    dtb = (root/dtbs[0]).read_bytes()
    check(properties(dtb), contract)
    for name in names:
        if name.endswith('.dtimg'):
            image = (root/name).read_bytes()
            if len(image) < 40 or image[:4] != bytes.fromhex('d7b7ab1e'):
                raise ValueError('wireless calibration DT framing header differs')
            size, offset = struct.unpack_from('>II', image, 32)
            if image[offset:offset+size] != dtb or offset+size != len(image):
                raise ValueError('wireless calibration DT framing payload differs')


def verify(m, directory, firmware=False, qualification_target=None):
    validate(m, firmware, qualification_target)
    root = directory.resolve(strict=True)
    for name, expected in m['artifacts'].items():
        p = root / name
        if p.is_symlink() or not p.is_file():
            raise ValueError('missing or symlink artifact: ' + name)
        h = hashlib.sha256()
        with p.open('rb') as f:
            for block in iter(lambda: f.read(1024 * 1024), b''):
                h.update(block)
        if h.hexdigest() != expected:
            raise ValueError('artifact digest differs: ' + name)
    if (root / 'kernel.release').read_text().strip() != m['kernel-release']:
        raise ValueError('release content differs')
    report = json.loads((root / 'module-cohort.json').read_text())
    if report.get('kernel_release') != m['kernel-release'] or report.get('symvers_sha256') != m['artifacts']['Module.symvers']:
        raise ValueError('module report is from another cohort')
    verify_unversioned_origin(m,report,root)
    if m['contract-version'] in (2, 3):
        imports = {r['name'].replace('-','_'):r for r in report['modules']}
        config = (root/'kernel.config').read_text().splitlines()
        calibration = m['features'].get('board-contracts', {}).get('wireless-calibration')
        if calibration is not None:
            for symbol, state in calibration['observed-config'].items():
                actual = 'y' if symbol+'=y' in config else 'm' if symbol+'=m' in config else 'n'
                if state != actual:
                    raise ValueError('wireless calibration config differs from artifact')
            check_wireless_calibration(m, root, calibration)
        for row in m['features']['features'].values():
            if row['selection'] == 'selected' and any(s+'=y' in config or s+'=m' in config for s in row.get('exclusive-config-symbols', [])):
                raise ValueError('competing feature providers in effective config')
            for component in row['components']:
                symbol = component['symbol']; state = component['state']
                expected = symbol + '=' + {'built-in':'y','modular':'m','not-selected':'n'}[state]
                if state == 'not-selected':
                    if symbol+'=y' in config or symbol+'=m' in config:raise ValueError('disabled feature is compiled')
                elif expected not in config:raise ValueError('feature config differs')
            selected=set(row.get('selection-symbols',[v['symbol'] for v in row['components']]))
            consumer_active=any(v['state']!='not-selected' and v['symbol'] in selected for v in row['components'])
            if consumer_active and (row['selection']=='unsupported' or (row['selection']=='not-selected' and row['configuration-requirements-met'])):
                raise ValueError('feature selection hides compiled consumer')
            required = {module['name'].replace('-','_') for module in row['required-modules']}
            pending = [component['module'].replace('-','_') for component in row['components'] if component['state']=='modular']
            visited = set()
            while pending:
                name = pending.pop()
                if name in visited:continue
                visited.add(name)
                if name not in required or name not in imports:
                    raise ValueError('incomplete feature module closure')
                pending.extend(n.replace('-','_') for n in imports[name]['depends'])
            for module in row['required-modules']:
                actual = imports.get(module['name'].replace('-','_'))
                if not actual or any(actual[k]!=module[k] for k in ('path','sha256')):
                    raise ValueError('feature module differs')
    if m['contract-version'] == 3:
        runpy.run_path(str(Path(__file__).with_name('assembly-contract.py')))['verify_evidence'](m, root)
    result = {'cohort-id': m['cohort-id'], 'artifacts-verified': len(m['artifacts']),
              'integration-scope': m['integration-scope'], 'qualification-target': target(m, firmware, qualification_target)}
    if m['contract-version'] == 3:
        result.update({'admission-stage': 'kernel-input', 'runtime-image-admission-required': True})
    return result

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('manifest', type=Path)
    p.add_argument('artifacts', type=Path)
    p.add_argument('--firmware-assembly', action='store_true')
    p.add_argument('--qualification-target', choices=('release','platform-alpha'),
                   help='firmware consumers default to release; structural checks use the declared published scope')
    a = p.parse_args()
    print(json.dumps(verify(json.loads(a.manifest.read_text()), a.artifacts, a.firmware_assembly, a.qualification_target)))
