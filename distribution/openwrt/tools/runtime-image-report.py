#!/usr/bin/env python3
"""Native runtime-image conformance report (SC-KERNEL runtime-image-v1/v2, ADR-0020).

Binds the native OpenWrt consumers installed in an actual root filesystem to the frozen
kernel input. Every check is derived from evidence produced here and kept in --evidence:

  * the unit identity / calibration fixtures (tests/test_unit_identity.py) and the kernel
    identity fixtures (tests/test_kernel_identity.py), executed against the files
    installed in the extracted root filesystem, never the source tree;
  * comparisons of the installed board profile with the cohort's consumer contracts;
  * static properties of the installed handlers, fstools and the assembled UBI image.

The report says nothing about hardware. SC-KERNEL's verify-runtime-image.py then checks it
against the image and the frozen manifest.

  runtime-image-report.py --manifest M --lock L --cohort DIR --rootfs-tree DIR
      --rootfs-artifact SQUASHFS --firmware-admission R.json --product SRC
      --source-commit SHA --job ID --evidence DIR --output report.json
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROLES = {
    'calibration-handler': ['etc/hotplug.d/firmware/10-unit-calibration', 'lib/unit-identity/factory.sh',
                            'lib/functions/caldata.sh'],
    'identity-handler': ['etc/board.d/04_unit_identity', 'lib/unit-identity/factory.sh',
                         'etc/uci-defaults/15_unit_identity_bridge'],
}
# Assembly v3 (native DSA): the board network handler is a further implementation role.
DSA_ROLES = {'network-handler': ['etc/board.d/02_network']}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def conf(text, key):
    m = re.search(rf'^{key}="?([^"\n]*)"?$', text, re.M)
    return m.group(1) if m else None


def fixtures(test, env_key, tree, out, extra=()):
    log = out.with_suffix('.log')
    r = subprocess.run([sys.executable, '-I', str(test), '--results', str(out), *extra],
                       env=dict(os.environ, **{env_key: str(tree)}), capture_output=True, text=True)
    log.write_text(r.stdout + r.stderr)
    if r.returncode != 0 or not out.exists():
        sys.exit(f'{test.name} failed against the installed files:\n{r.stdout}{r.stderr}')
    return set(json.loads(out.read_text())['passed'])


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for n in ('manifest', 'lock', 'cohort', 'rootfs-tree', 'rootfs-artifact', 'firmware-admission', 'product',
              'evidence', 'output'):
        a.add_argument('--' + n, type=Path, required=True)
    a.add_argument('--source-commit', required=True)
    a.add_argument('--job', required=True)
    x = a.parse_args()
    m = json.loads(x.manifest.read_text())
    lock = json.loads(x.lock.read_text())
    contracts = m['features']['board-contracts']
    tree = x.rootfs_tree
    x.evidence.mkdir(parents=True, exist_ok=True)
    tests = x.product / 'distribution/openwrt/tests'

    confs = sorted((tree / 'lib/board-identity').glob('*.conf'))
    if len(confs) != 1:
        sys.exit(f'expected one installed board identity profile, found {len(confs)}')
    profile = confs[0]
    ptext = profile.read_text()
    rel = lambda p: str(p.relative_to(tree))
    files = {role: {f: sha(tree / f) for f in names} for role, names in ROLES.items()}
    files['calibration-profile'] = {rel(profile): sha(profile)}
    files['identity-profile'] = {rel(profile): sha(profile)}
    v3 = m['assembly']['version'] == 3
    if v3:
        files.update({role: {f: sha(tree / f) for f in names} for role, names in DSA_ROLES.items()})
        files['network-profile'] = {rel(profile): sha(profile)}

    ui = fixtures(tests / 'test_unit_identity.py', 'SC_UNIT_IDENTITY_TREE', tree, x.evidence / 'unit-identity-fixtures.json')
    ki = fixtures(tests / 'test_kernel_identity.py', 'SC_KERNEL_IDENTITY_TREE', tree,
                  x.evidence / 'kernel-identity-fixtures.json', ('--notes', str(x.cohort / 'kernel.notes')))
    fa = json.loads(x.firmware_admission.read_text())

    factory = (tree / 'lib/unit-identity/factory.sh').read_text()
    cal_h = (tree / 'etc/hotplug.d/firmware/10-unit-calibration').read_text()
    id_h = (tree / 'etc/board.d/04_unit_identity').read_text()
    cg = tree / 'bin/config_generate'
    wc, hi = contracts['wireless-calibration'], contracts['hardware-identity']
    radios = sorted((r['firmware'], r['factory-file'], str(r['offset']), str(r['length'])) for r in wc['radios'])
    served = sorted(tuple(e.split('|')[:4]) for e in (conf(ptext, 'CALIBRATION') or '').split())
    ports = [p.split('|') for p in (conf(ptext, 'ETHERNET_PORTS') or '').split()]
    stock_map = hi['stock-file-import']['stock-board-mapping']
    mac_offsets = {v['mac-offset'] for v in hi['wireless-nodes'].values()}
    kcfg = (x.cohort / 'kernel.config').read_text()
    fstools_bins = [p for p in [tree / 'sbin/mount_root', *sorted((tree / 'usr/lib').glob('libfstools*')),
                                *sorted((tree / 'lib').glob('libfstools*'))] if p.is_file()]
    vols = {v['name']: v for v in fa['ubi'].get('volumes', {}).values()}
    notes_sha = sha(x.cohort / 'kernel.notes')

    evidence = {
        'factory-read-only': {
            'fixture unchanged after every handler run (read-only fixture)': 'factory-read-only: factory fixture unchanged' in ui,
            'factory mounted read-only': '-o ro' in factory and re.search(r'mount -t "\$FACTORY_FS" -o ro', factory) is not None,
            'no handler writes into the factory tree': not re.search(r'>\s*"?\$(UI_FACTORY|UI_MNT|src)', cal_h + id_h + factory),
            'contract partition is read-only': contracts['wireless-calibration']['factory-partition']['read-only'] is True,
        },
        'calibration-exact-size': {
            'profile serves exactly the contract radios (name, file, offset, length)': radios == served,
            'valid calibration served at the contract length': 'valid calibration served' in ui,
            'short factory file refused': 'calibration refused: short file' in ui,
        },
        'calibration-chip-and-factory-mac': {
            'MT7915 chip id': conf(ptext, 'CAL_CHIP_ID_LE') == '1579' and wc['driver'] == 'mt7915',
            'MAC offset matches the contract': mac_offsets == {int(conf(ptext, 'CAL_MAC_OFFSET') or -1)},
            'MAC fields are the contract factory fields': [e.split('|')[4] for e in (conf(ptext, 'CALIBRATION') or '').split()]
                == [hi['factory-fields']['wifi-2ghz'], hi['factory-fields']['wifi-5ghz']],
            'wrong chip refused': 'calibration refused: wrong chip id' in ui,
            'wrong-unit MAC refused': 'calibration refused: calibration MAC differs from factory' in ui,
        },
        'calibration-precal-policy': {
            'pre-calibration flag byte 98 must be zero': conf(ptext, 'CAL_PRECAL_OFFSET') == '98',
            'flag set refused': 'calibration refused: pre-calibration flag set' in ui,
        },
        'calibration-missing-invalid-refused': {
            'missing factory file refused': 'calibration refused: missing file' in ui,
            'missing factory record refused': 'calibration refused: factory identity record missing' in ui,
            'refusal aborts the firmware request': 'echo -1 > "/sys/$DEVPATH/loading"' in cal_h,
            'no static calibration in the common root': not any((tree / d / 'mediatek/calibration').exists()
                                                                for d in ('lib/firmware', 'usr/lib/firmware')),
        },
        'identity-stable-physical-roles': {
            'bridge keeps factory macbr': 'bridge keeps factory macbr' in ui,
            'derivation equals SC-KERNEL domain-separated-local-v1': 'derived addresses equal SC-KERNEL domain-separated-local-v1' in ui,
            'ports are the contract Ethernet MAC nodes, in order': [p[1] for p in ports] == hi.get('mac-nodes', hi['ethernet-nodes']),
            'stock files follow the board mapping': {p[2]: p[0] for p in ports} == stock_map,
            'factory fields are the contract fields': (conf(ptext, 'FIELD_BRIDGE'), conf(ptext, 'FIELD_WIFI2'), conf(ptext, 'FIELD_WIFI5'))
                == (hi['factory-fields']['bridge'], hi['factory-fields']['wifi-2ghz'], hi['factory-fields']['wifi-5ghz']),
            'outcome recorded': 'status records provisioned/derived' in ui,
        },
        'identity-existing-uci-preserved': {
            'handler writes board.json defaults only (no uci command)': not re.search(r'(^|[;&|\s])uci\s', id_h)
                and 'ucidef_set_network_device_mac' in id_h,
            'board.json applies only when no network configuration exists': cg.is_file() and '[ ! -s /etc/config/network ]' in cg.read_text(),
            'explicit stock address wins over derivation': 'explicit stock address wins' in ui,
            'bridge address applied to its UCI device only when unset': 'bridge address applied to the UCI bridge device' in ui
                and 'existing bridge address never changed' in ui and 'bridge step leaves port and interface sections unchanged' in ui,
            'invalid explicit record never replaced': 'invalid explicit record applies nothing' in ui,
        },
        'identity-collisions-observable': {
            'collision applies nothing and is reported': 'case-insensitive collision applies nothing and is reported' in ui,
            'incomplete factory record observable': 'incomplete factory record applies nothing' in ui,
            'missing factory record observable': 'missing factory record is observable' in ui,
        },
        'virtual-cellular-unchanged': {
            'only declared Ethernet ports and the bridge are addressed': all(p[0].startswith('eth') for p in ports),
            'no CCMNI reference in identity handler or profile': 'ccmni' not in (id_h + ptext).lower(),
        },
        'kernel-notes-consumer-checked': {
            'preinit consumer fixtures pass against the installed hook': len(ki) == 5,
            'installed expectation equals the frozen lock': (tree / 'lib/kernel-identity/notes.sha256').read_text().strip()
                == lock['runtime-kernel-notes-sha256'] == notes_sha,
            'manifest kernel.notes artifact matches': m['artifacts'].get(m['assembly']['kernel-notes-artifact']) == notes_sha,
        },
        'native-fstools-contract-checked': {
            'fstools mount_root and preinit hook installed': all((tree / f).exists() for f in
                ('sbin/mount_root', 'lib/preinit/80_mount_root')),
            'fstools looks for the rootfs_data volume': any(b'rootfs_data' in p.read_bytes() for p in fstools_bins),
            'UBI image: static rootfs, fixed dynamic rootfs_data, cohort kernel bad-PEB reserve kept, admitted':
                fa['findings'] == []
                and vols.get('rootfs', {}).get('type') == 'static'
                and vols.get('rootfs_data', {}).get('type') == 'dynamic' and vols['rootfs_data'].get('autoresize') is False
                and fa['ubi'].get('layout', {}).get('unallocated_pebs') == 0
                and fa['ubi']['layout'].get('kernel_bad_peb_reserve') == fa['ubi']['layout'].get('bad_peb_reserve'),
            'kernel has SquashFS, UBIFS and overlayfs built in': all(f'{s}=y' in kcfg.splitlines()
                for s in ('CONFIG_SQUASHFS', 'CONFIG_UBIFS_FS', 'CONFIG_OVERLAY_FS')),
        },
    }
    if v3:
        sw, roles = contracts['ethernet-switching'], hi['native-interface-roles']
        users = {name: row for name, row in roles['physical'].items() if row['kind'] == 'dsa-user'}
        dsa_ports = dict(p.split('|') for p in (conf(ptext, 'DSA_USER_PORTS') or '').split())
        net_h = (tree / 'etc/board.d/02_network').read_text()
        release = (x.cohort / 'kernel.release').read_text().strip()
        mods = {p.name for p in (tree / 'lib/modules' / release).glob('*.ko')}
        conduit = [p[0] for p in ports if p[1].endswith('mac@%d' % sw['conduit-mac'])]
        evidence['switch-dsa-native-topology'] = {
            'contract selects native MT7530 DSA': sw['selected-implementation'] == 'dsa-mt7530',
            'exact cohort DSA modules installed': {'mt7530.ko', 'mt7530-mdio.ko', 'tag_mtk.ko', 'pcs-mtk-lynxi.ko',
                                                   'mtk-ge.ko', 'mtk-phy-lib.ko'} <= mods,
            'profile user ports are the contract user ports': set(dsa_ports) == set(sw['user-ports'].values()) == set(users),
            'conduit is the contract CPU MAC': set(dsa_ports.values()) == set(conduit) == set(roles['conduits']),
            'LAN bridges the user port, never the conduit, on DSA':
                all('ucidef_set_interface_lan "eth0 %s"' % u in net_h for u in dsa_ports)
                and all('/sys/class/net/%s' % u in net_h for u in dsa_ports),
            'no swconfig dependency selected': not (tree / 'sbin/swconfig').exists(),
        }
        evidence['switch-dsa-physical-identity'] = {
            'user port carries its conduit allocation (installed fixtures)':
                'switch-dsa-physical-identity: lan1 carries the eth1 allocation, conduit related' in ui,
            'roles: user and conduit share one provisioned role': all(roles['conduits'][r['conduit']]['provisioned-role']
                == r['provisioned-role'] == r['conduit'] and dsa_ports.get(u) == r['conduit'] for u, r in users.items()),
            'user port recorded in the provisioning outcome': 'DSA user port recorded' in ui,
            'swconfig images keep the conduit identity': 'no DSA user port: swconfig identity unchanged' in ui,
        }
    checks = {k: all(v.values()) for k, v in evidence.items()}
    if set(checks) != set(m['assembly']['required-runtime-checks']):
        sys.exit('report checks differ from the cohort obligations')
    report = {'version': 2 if v3 else 1, 'kernel-cohort-id': m['cohort-id'],
              'consumer-contracts': m['assembly']['consumer-contracts'],
              'rootfs-artifact-sha256': sha(x.rootfs_artifact), 'source-commit': x.source_commit,
              'scbuild-job': x.job, 'architecture': m['profile']['architecture'], 'files': files, 'checks': checks}
    (x.evidence / 'runtime-checks-evidence.json').write_text(json.dumps(evidence, indent=1, sort_keys=True) + '\n')
    x.output.write_text(json.dumps(report, indent=1, sort_keys=True) + '\n')
    failed = {k: [n for n, ok in v.items() if not ok] for k, v in evidence.items() if not checks[k]}
    print(f'runtime image report: {sum(checks.values())}/{len(checks)} native checks pass')
    for k, v in failed.items():
        print(f'  {k}: {v}')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
