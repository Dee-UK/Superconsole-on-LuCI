"""Kernel input admission and independent runtime-image qualification (cohort v3)."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import runpy

REQUIRED_CHECKS = {
    'factory-read-only', 'calibration-exact-size', 'calibration-chip-and-factory-mac',
    'calibration-precal-policy', 'calibration-missing-invalid-refused',
    'identity-stable-physical-roles', 'identity-existing-uci-preserved',
    'identity-collisions-observable', 'virtual-cellular-unchanged',
    'kernel-notes-consumer-checked', 'native-fstools-contract-checked',
}
ROLES = {'calibration-handler', 'calibration-profile', 'identity-handler', 'identity-profile'}
DSA_CHECKS = {'switch-dsa-native-topology', 'switch-dsa-physical-identity'}
DSA_ROLES = {'network-handler', 'network-profile'}


def switch_consumer_contract(m):
    return {'feature': m['features']['features']['ethernet-switch'],
            'topology': m['features']['board-contracts']['ethernet-switching']}


def feature_runtime(m):
    """Assembly v3 opts into feature-specific image evidence; old freezes stay v1/v2."""
    switch = m.get('features', {}).get('features', {}).get('ethernet-switch', {})
    if (switch.get('selection') != 'selected' or switch.get('implementation') != 'dsa-mt7530' or
            switch.get('configuration-requirements-met') is not True):
        raise ValueError('assembly v3 requires the declared complete native DSA selection')
    identity = m.get('features', {}).get('board-contracts', {}).get('hardware-identity', {})
    roles = identity.get('native-interface-roles', {}) if isinstance(identity, dict) else {}
    if (not isinstance(identity, dict) or type(identity.get('version')) is not int or identity['version'] != 2 or
            type(identity.get('software-provisioning-complete')) is not bool or
            not isinstance(roles, dict) or
            set(roles) != {'version', 'physical', 'conduits'} or type(roles['version']) is not int or
            roles['version'] != 1 or not isinstance(roles['physical'], dict) or not roles['physical'] or
            not isinstance(roles['conduits'], dict) or not roles['conduits']):
        raise ValueError('DSA identity must distinguish physical ports and nonphysical conduits')
    names = set(roles['physical']) | set(roles['conduits'])
    if (set(roles['physical']) & set(roles['conduits']) or
            any(not isinstance(n, str) or not re.fullmatch('[a-zA-Z0-9_.:-]{1,15}', n) for n in names)):
        raise ValueError('invalid or ambiguous native interface role')
    used, allocations = {}, set()
    for name, row in roles['physical'].items():
        if (not isinstance(row, dict) or row.get('kind') not in ('mac', 'dsa-user') or
                not isinstance(row.get('provisioned-role'), str) or not row['provisioned-role'] or
                row['provisioned-role'] in allocations):
            raise ValueError('invalid physical identity role')
        allocations.add(row['provisioned-role'])
        if row['kind'] == 'dsa-user':
            conduit = row.get('conduit')
            if not isinstance(conduit, str):
                raise ValueError('DSA conduit reference absent')
            parent = roles['conduits'].get(conduit, {})
            if (set(row) != {'kind', 'provisioned-role', 'conduit'} or
                    not isinstance(parent, dict) or set(parent) != {'physical', 'provisioned-role'} or parent['physical'] is not False or
                    not isinstance(parent['provisioned-role'], str) or not parent['provisioned-role']):
                raise ValueError('DSA user/conduit provisioning role differs')
            used.setdefault(conduit, set()).add(row['provisioned-role'])
        elif set(row) != {'kind', 'provisioned-role'}:
            raise ValueError('invalid direct MAC role')
    if set(used) != set(roles['conduits']):
        raise ValueError('unreferenced DSA conduit identity')
    if any(roles['conduits'][name]['provisioned-role'] not in values for name, values in used.items()):
        raise ValueError('conduit identity must name its declared user-port allocation')
    board = m['features']['board-contracts'].get('ethernet-switching', {})
    topology = board.get('native-topology', {}) if isinstance(board, dict) else {}
    if (not isinstance(board, dict) or type(board.get('version')) is not int or board['version'] != 1 or
            board.get('selected-implementation') != 'dsa-mt7530' or
            not isinstance(topology, dict) or set(topology) != {'version', 'conduit-interface'} or
            type(topology['version']) is not int or topology['version'] != 1 or
            not isinstance(topology['conduit-interface'], str) or
            set(roles['conduits']) != {topology['conduit-interface']} or
            type(board.get('cpu-port')) is not int or board['cpu-port'] not in (5, 6) or
            not isinstance(board.get('user-ports'), dict) or not board['user-ports']):
        raise ValueError('native DSA board topology absent or inconsistent')
    ports = board['user-ports']
    if (any(not isinstance(p, str) or not re.fullmatch('[0-6]', p) or int(p) == board['cpu-port'] for p in ports) or
            any(not isinstance(name, str) for name in ports.values()) or
            len(set(ports.values())) != len(ports) or
            set(ports.values()) != {name for name, row in roles['physical'].items() if row['kind'] == 'dsa-user'}):
        raise ValueError('DSA user-port topology and physical identity differ')
    return {'ethernet-switch': {'implementation': 'dsa-mt7530',
            'checks': sorted(DSA_CHECKS), 'file-roles': sorted(DSA_ROLES)}}

def digest(data): return hashlib.sha256(data).hexdigest()
def canonical(value): return digest(json.dumps(value, sort_keys=True, separators=(',', ':')).encode())
def sha(value): return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value) is not None

def validate(m):
    a = m.get('assembly')
    keys = {'version', 'stage', 'frozen', 'freeze-id', 'binary-source-cohort', 'binary-artifacts',
            'features-artifact', 'profile-artifact', 'firmware-inventory-artifact', 'firmware-inventory-lock-artifact',
            'bootstrap-artifact', 'embedded-bootstrap-artifact', 'kernel-identity-artifact',
            'kernel-notes-artifact', 'consumer-contracts', 'required-runtime-checks',
            'runtime-image-admission-required', 'hardware-qualified', 'deployment-authorised'}
    if isinstance(a, dict) and a.get('version') in (2, 3):
        keys.add('boot-memory-artifact')
    if isinstance(a, dict) and a.get('version') == 3:
        keys.add('feature-runtime-checks')
    if not isinstance(a, dict) or set(a) != keys:
        raise ValueError('incomplete v3 assembly contract')
    if (type(a['version']) is not int or a['version'] not in (1, 2, 3) or a['stage'] != 'kernel-input' or
            a['frozen'] is not True or a['runtime-image-admission-required'] is not True or
            a['hardware-qualified'] is not False or a['deployment-authorised'] is not False or
            m['qualification'].get('published-target') != 'platform-alpha'):
        raise ValueError('invalid frozen Alpha assembly scope')
    switch = m.get('features', {}).get('features', {}).get('ethernet-switch', {})
    if switch.get('selection') == 'selected' and switch.get('implementation') == 'dsa-mt7530' and a['version'] != 3:
        raise ValueError('native DSA assembly requires feature-specific v3 admission')
    if (not isinstance(a['freeze-id'], str) or not re.fullmatch('[a-zA-Z0-9._+-]+', a['freeze-id']) or
            not isinstance(a['binary-source-cohort'], str) or not a['binary-source-cohort']):
        raise ValueError('missing frozen input identity')
    if a['version'] in (2, 3) and (not isinstance(a['boot-memory-artifact'], str) or a['boot-memory-artifact'] not in m['artifacts']):
        raise ValueError('missing boot-memory admission evidence')
    binary = a['binary-artifacts']
    if not isinstance(binary, dict) or not {'Image.gz', 'kernel.config', 'Module.symvers', 'modules.tar.gz', 'features.json'} <= binary.keys():
        raise ValueError('incomplete frozen binary origin')
    if any(not sha(value) or m['artifacts'].get(name) != value for name, value in binary.items()):
        raise ValueError('frozen binary artifact changed')
    for key in ('features-artifact', 'profile-artifact', 'firmware-inventory-artifact', 'firmware-inventory-lock-artifact', 'bootstrap-artifact',
                'embedded-bootstrap-artifact', 'kernel-identity-artifact', 'kernel-notes-artifact'):
        if not isinstance(a[key], str) or a[key] not in m['artifacts']:
            raise ValueError('missing assembly evidence artifact: '+key)
    required_checks = REQUIRED_CHECKS
    if a['version'] == 3:
        if a['feature-runtime-checks'] != feature_runtime(m):
            raise ValueError('feature runtime obligations differ')
        required_checks = REQUIRED_CHECKS | DSA_CHECKS
    if (not isinstance(a['required-runtime-checks'], list) or
            any(not isinstance(v, str) for v in a['required-runtime-checks']) or
            set(a['required-runtime-checks']) != required_checks or len(a['required-runtime-checks']) != len(required_checks)):
        raise ValueError('runtime obligations cannot be omitted')
    contracts = m['features'].get('board-contracts', {})
    if not {'hardware-identity', 'wireless-calibration', 'wireless-firmware'} <= contracts.keys():
        raise ValueError('missing native runtime consumer contracts')
    if a['version'] < 3 and contracts['hardware-identity'].get('version') == 2:
        raise ValueError('physical/conduit identity requires assembly v3')
    expected = {name: canonical(contracts[name]) for name in ('hardware-identity', 'wireless-calibration', 'wireless-firmware')}
    if a['version'] == 3:
        expected['ethernet-switch'] = canonical(switch_consumer_contract(m))
    if a['consumer-contracts'] != expected:
        raise ValueError('runtime obligations describe another kernel/profile')
    return a

def verify_evidence(m, root):
    a = validate(m)
    if a['version'] in (2, 3):
        memory = runpy.run_path(str(Path(__file__).resolve().parents[1]/'reserved-memory/qualify.py'))
        if json.loads((root/a['boot-memory-artifact']).read_text()) != memory['qualify'](root):
            raise ValueError('boot-memory admission evidence differs')
    if json.loads((root/a['features-artifact']).read_text()) != m['features']:
        raise ValueError('Alpha feature evidence differs')
    if digest((root/a['profile-artifact']).read_bytes()) != m['features']['profile-sha256']:
        raise ValueError('Alpha profile evidence differs')
    inventory = json.loads((root/a['firmware-inventory-artifact']).read_text())
    source_lock = json.loads((root/a['firmware-inventory-lock-artifact']).read_text())
    if (inventory.get('version') != 1 or inventory.get('soc') != m['profile']['soc'] or
            inventory.get('config-sha256') != m['artifacts']['kernel.config'] or
            inventory.get('module-cohort-sha256') != m['artifacts']['module-cohort.json'] or
            inventory.get('profile-sha256') != m['features']['profile-sha256'] or
            inventory.get('lock-sha256') != m['artifacts'][a['firmware-inventory-lock-artifact']]):
        raise ValueError('firmware inventory belongs to another build/profile')
    for name in ('wireless-stack', 'wireless-mt7915', 'usb', 'nand', 'ubi'):
        if inventory.get('features', {}).get(name, {}).get('complete') is not True:
            raise ValueError('firmware dependency inventory unresolved')
    for name in ('usb', 'nand', 'ubi'):
        if inventory['features'][name] != {**source_lock['features'][name], 'firmware': [], 'complete': True}:
            raise ValueError('firmware dependency source closure differs')
    fw = m['features']['board-contracts']['wireless-firmware']
    if (inventory['features']['wireless-stack']['firmware'] != fw['regulatory-files'] or
            inventory['features']['wireless-mt7915']['firmware'] != fw['files']):
        raise ValueError('wireless dependency inventory differs')
    identity = json.loads((root/a['kernel-identity-artifact']).read_text())
    if (identity.get('version') != 1 or identity.get('kernel-image-sha256') != m['artifacts']['Image.gz'] or
            identity.get('notes-sha256') != m['artifacts'][a['kernel-notes-artifact']] or
            identity.get('bootstrap-sha256') != m['artifacts'][a['bootstrap-artifact']] or
            identity.get('embedded-bootstrap-sha256') != m['artifacts'][a['embedded-bootstrap-artifact']] or
            identity.get('bootstrap-exactly-carried-by-image') is not True):
        raise ValueError('kernel/bootstrap identity evidence differs')
    bootstrap = json.loads((root/m['boot']['bootstrap-receipt']).read_text())
    if bootstrap.get('output-sha256') != m['artifacts'][a['bootstrap-artifact']]:
        raise ValueError('bootstrap policy and payload differ')

def rooted_path(root, name, follow_final=True):
    """Resolve Linux image symlinks beneath root, including absolute link targets.

    Path.resolve() interprets /bin/busybox against the build host. Never read a
    host file through an image link, or reject a valid native absolute link.
    """
    if not isinstance(name, str): raise ValueError('invalid runtime image path')
    path = PurePosixPath(name)
    if path.is_absolute() or '..' in path.parts or not path.parts:
        raise ValueError('invalid runtime image path')
    pending = list(path.parts); resolved = []; links = 0
    while pending:
        part = pending.pop(0)
        if part == '.': continue
        if part == '..':
            if not resolved: raise ValueError('runtime image link escapes root')
            resolved.pop(); continue
        candidate = root.joinpath(*resolved, part)
        if candidate.is_symlink() and (pending or follow_final):
            links += 1
            if links > 40: raise ValueError('runtime image symlink loop')
            link = PurePosixPath(candidate.readlink().as_posix())
            if link.is_absolute():
                resolved = []; parts = list(link.parts[1:])
            else:
                parts = list(link.parts)
            pending = parts + pending
        else:
            resolved.append(part)
    return root.joinpath(*resolved)

def file_in(root, name):
    target = rooted_path(root, name)
    if not target.is_file():
        raise ValueError('runtime image file missing or not regular')
    return target

def verify_runtime_image(m, rootfs, artifact, report):
    a = validate(m); root = rootfs.resolve(strict=True)
    required = {'version', 'kernel-cohort-id', 'consumer-contracts', 'rootfs-artifact-sha256',
                'source-commit', 'scbuild-job', 'architecture', 'files', 'checks'}
    report_version = 2 if a['version'] == 3 else 1
    if not isinstance(report, dict) or set(report) != required or type(report['version']) is not int or report['version'] != report_version:
        raise ValueError('invalid runtime-image admission report')
    if (report['kernel-cohort-id'] != m['cohort-id'] or report['consumer-contracts'] != a['consumer-contracts'] or
            report['rootfs-artifact-sha256'] != digest(artifact.read_bytes()) or
            report['architecture'] != m['profile']['architecture'] or
            not isinstance(report['source-commit'], str) or not re.fullmatch('[0-9a-f]{40}', report['source-commit']) or
            not isinstance(report['scbuild-job'], str) or not report['scbuild-job']):
        raise ValueError('runtime report is not bound to this image and frozen kernel')
    if (not isinstance(report['checks'], dict) or set(report['checks']) != set(a['required-runtime-checks']) or
            any(value is not True for value in report['checks'].values())):
        raise ValueError('native runtime qualification is incomplete')
    required_roles = ROLES | (DSA_ROLES if a['version'] == 3 else set())
    if not isinstance(report['files'], dict) or set(report['files']) != required_roles:
        raise ValueError('missing native runtime implementation roles')
    for role, files in report['files'].items():
        if not isinstance(files, dict) or not files:
            raise ValueError('missing native runtime files: '+role)
        for name, value in files.items():
            if not sha(value) or digest(file_in(root, name).read_bytes()) != value:
                raise ValueError('native runtime file differs: '+role)
    firmware = m['features']['board-contracts']['wireless-firmware']
    for name, value in {**firmware['files'], **firmware['regulatory-files']}.items():
        if digest(file_in(root, 'lib/firmware/'+name).read_bytes()) != value:
            raise ValueError('firmware payload differs from frozen kernel contract')
    for row in m['features']['board-contracts']['wireless-calibration']['radios']:
        path = rooted_path(root, 'lib/firmware/'+row['firmware'], follow_final=False)
        if path.exists() and not path.is_symlink():
            raise ValueError('per-unit calibration must not be embedded in common rootfs')
        if path.is_symlink():
            target = PurePosixPath(path.readlink().as_posix())
            if not target.is_absolute() or '..' in target.parts or len(target.parts) < 3 or target.parts[1] not in ('tmp', 'run'):
                raise ValueError('calibration link must target per-boot runtime storage')
    for name in ('sbin/init', 'sbin/mount_root'):
        file_in(root, name)
    return {'stage': 'runtime-image', 'kernel-cohort-id': m['cohort-id'],
            'rootfs-artifact-sha256': report['rootfs-artifact-sha256'],
            'native-runtime-checks': len(a['required-runtime-checks']), 'hardware-qualified': False,
            'deployment-authorised': False}
