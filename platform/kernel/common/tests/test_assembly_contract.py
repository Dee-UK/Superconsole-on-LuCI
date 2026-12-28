#!/usr/bin/env python3
"""Offline staged admission failures; synthetic images do not qualify a product image."""
import copy
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import struct
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
A = runpy.run_path(str(BASE/'tools/assembly-contract.py'))
I = runpy.run_path(str(BASE/'tools/describe-kernel-identity.py'))
F = runpy.run_path(str(BASE/'tools/qualify-firmware-inventory.py'))
sha = lambda b: hashlib.sha256(b).hexdigest()


def manifest():
    contracts = {'hardware-identity': {'software-provisioning-complete': False},
        'wireless-calibration': {'radios': [{'firmware': 'mediatek/calibration/wifi.bin'}]},
        'wireless-firmware': {'files': {'mediatek/mcu.bin': sha(b'mcu')},
                              'regulatory-files': {'regulatory.db': sha(b'regdb')}}}
    artifacts = {n: sha(n.encode()) for n in ('Image.gz', 'kernel.config', 'Module.symvers', 'modules.tar.gz', 'features.json')}
    a = {'version': 1, 'stage': 'kernel-input', 'frozen': True, 'freeze-id': 'e5-alpha-1',
        'binary-source-cohort': 'source.1', 'binary-artifacts': dict(artifacts),
        'consumer-contracts': {k: A['canonical'](v) for k, v in contracts.items()},
        'required-runtime-checks': sorted(A['REQUIRED_CHECKS']), 'runtime-image-admission-required': True,
        'hardware-qualified': False, 'deployment-authorised': False}
    for key in ('features-artifact', 'profile-artifact', 'firmware-inventory-artifact',
                'firmware-inventory-lock-artifact', 'bootstrap-artifact', 'embedded-bootstrap-artifact',
                'kernel-identity-artifact', 'kernel-notes-artifact'):
        a[key] = key+'.json'; artifacts[a[key]] = sha(key.encode())
    return {'cohort-id': 'e5-alpha-1', 'qualification': {'published-target': 'platform-alpha'},
            'profile': {'architecture': 'aarch64'}, 'artifacts': artifacts,
            'features': {'board-contracts': contracts}, 'assembly': a}


def dsa_manifest(m=None):
    m = manifest() if m is None else m
    m['features']['features'] = {'ethernet-switch': {'selection': 'selected',
        'implementation': 'dsa-mt7530', 'configuration-requirements-met': True}}
    m['features']['board-contracts']['hardware-identity'].update({'version': 2,
        'native-interface-roles': {'version': 1,
            'physical': {'wired0': {'kind': 'mac', 'provisioned-role': 'port-a'},
                         'lan1': {'kind': 'dsa-user', 'conduit': 'cpu1', 'provisioned-role': 'port-b'}},
            'conduits': {'cpu1': {'physical': False, 'provisioned-role': 'port-b'}}}})
    m['features']['board-contracts']['ethernet-switching'] = {'version': 1,
        'selected-implementation': 'dsa-mt7530', 'cpu-port': 5, 'user-ports': {'0': 'lan1'},
        'native-topology': {'version': 1, 'conduit-interface': 'cpu1'}}
    a = m['assembly']; a['version'] = 3
    a['boot-memory-artifact'] = 'boot-memory.json'; m['artifacts']['boot-memory.json'] = sha(b'memory')
    a['feature-runtime-checks'] = A['feature_runtime'](m)
    a['required-runtime-checks'] = sorted(A['REQUIRED_CHECKS'] | A['DSA_CHECKS'])
    a['consumer-contracts'] = {k: A['canonical'](m['features']['board-contracts'][k])
                             for k in ('hardware-identity', 'wireless-calibration', 'wireless-firmware')}
    a['consumer-contracts']['ethernet-switch'] = A['canonical'](A['switch_consumer_contract'](m))
    return m


class Assembly(unittest.TestCase):
    def test_legacy_assembly_cannot_opt_out_of_dsa_runtime_checks(self):
        m = manifest()
        m['features']['features'] = {'ethernet-switch': {'selection': 'selected', 'implementation': 'dsa-mt7530'}}
        with self.assertRaisesRegex(ValueError, 'native DSA assembly requires'):
            A['validate'](m)

    def test_dsa_kernel_input_requires_explicit_feature_checks_and_identity_roles(self):
        m = dsa_manifest(); A['validate'](m)
        for change in ('checks', 'roles', 'feature', 'switch-hash', 'version'):
            bad = copy.deepcopy(m)
            if change == 'checks': bad['assembly']['required-runtime-checks'].remove('switch-dsa-native-topology')
            elif change == 'roles': bad['features']['board-contracts']['hardware-identity']['version'] = 1
            elif change == 'feature': bad['assembly']['feature-runtime-checks']['ethernet-switch']['file-roles'].pop()
            elif change == 'switch-hash': bad['assembly']['consumer-contracts'].pop('ethernet-switch')
            else: bad['assembly']['version'] = 2
            with self.subTest(change=change), self.assertRaises(ValueError): A['validate'](bad)

    def test_dsa_physical_identity_cannot_alias_another_port_or_conduit_role(self):
        for change in ('collision', 'physical-conduit', 'orphan', 'wrong-allocation', 'missing-conduit'):
            m = dsa_manifest(); roles = m['features']['board-contracts']['hardware-identity']['native-interface-roles']
            if change == 'collision': roles['physical']['wired0']['provisioned-role'] = 'port-b'
            elif change == 'physical-conduit': roles['conduits']['cpu1']['physical'] = True
            elif change == 'orphan': roles['conduits']['unused'] = {'physical': False, 'provisioned-role': 'extra'}
            elif change == 'wrong-allocation': roles['conduits']['cpu1']['provisioned-role'] = 'port-a'
            else: roles['physical']['lan1'].pop('conduit')
            with self.subTest(change=change), self.assertRaises(ValueError): A['feature_runtime'](m)

    def test_dsa_board_topology_is_bound_to_native_roles(self):
        for change in ('cpu-user', 'port-name', 'conduit', 'missing', 'hash'):
            m = dsa_manifest(); board = m['features']['board-contracts']['ethernet-switching']
            if change == 'cpu-user': board['cpu-port'] = 0
            elif change == 'port-name': board['user-ports']['0'] = 'other'
            elif change == 'conduit': board['native-topology']['conduit-interface'] = 'other'
            elif change == 'missing': board.pop('native-topology')
            else: board['mdio-address'] = 30  # Shape stays valid, digest must still reject drift.
            with self.subTest(change=change), self.assertRaises(ValueError): A['validate'](m)

    def test_dsa_runtime_v2_requires_native_network_files_and_both_feature_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            m, fs, artifact, report = self.fixture(Path(tmp)); dsa_manifest(m)
            report.update({'version': 2, 'consumer-contracts': m['assembly']['consumer-contracts'],
                           'checks': {k: True for k in m['assembly']['required-runtime-checks']}})
            for role in A['DSA_ROLES']:
                name = 'etc/native/' + role; (fs / name).write_bytes(role.encode())
                report['files'][role] = {name: sha(role.encode())}
            self.assertEqual(A['verify_runtime_image'](m, fs, artifact, report)['native-runtime-checks'], 13)
            for change in ('legacy-report', 'missing-check', 'false-check', 'missing-file', 'changed-file'):
                bad = copy.deepcopy(report)
                if change == 'legacy-report': bad['version'] = 1
                elif change == 'missing-check': bad['checks'].pop('switch-dsa-physical-identity')
                elif change == 'false-check': bad['checks']['switch-dsa-native-topology'] = False
                elif change == 'missing-file': bad['files'].pop('network-profile')
                else: bad['files']['network-profile']['etc/native/network-profile'] = 'f' * 64
                with self.subTest(change=change), self.assertRaises(ValueError):
                    A['verify_runtime_image'](m, fs, artifact, bad)

    def test_kernel_input_retains_incomplete_consumer_state(self):
        m = manifest(); A['validate'](m)
        self.assertFalse(m['features']['board-contracts']['hardware-identity']['software-provisioning-complete'])
        for key, value in [('runtime-image-admission-required', False), ('frozen', False),
                           ('hardware-qualified', True), ('deployment-authorised', True), ('freeze-id', None)]:
            bad = copy.deepcopy(m); bad['assembly'][key] = value
            with self.assertRaises(ValueError): A['validate'](bad)

    def test_published_alpha_requires_explicit_scope_and_resolved_kernel_inputs(self):
        path = BASE.parent/'mt6890/cohorts/e5-alpha-1.json'
        if not path.exists(): self.skipTest('publication follows the contract commit')
        m = json.loads(path.read_text())
        c = runpy.run_path(str(BASE/'tools/verify-artifacts.py'))
        c['validate'](m, True, 'platform-alpha')
        with self.assertRaises(ValueError): c['validate'](m, True)
        for section in ('boot', 'storage', 'runtime-dependencies'):
            bad = copy.deepcopy(m); bad[section]['complete'] = False
            with self.assertRaises(ValueError): c['validate'](bad, True, 'platform-alpha')
        for feature in ('wireless-mt7915', 'usb', 'nand', 'ubi'):
            bad = copy.deepcopy(m); bad['features']['features'][feature]['firmware-inventory-complete'] = False
            with self.assertRaises(ValueError): c['validate'](bad, True, 'platform-alpha')
        old = copy.deepcopy(m); old['contract-version'] = 2; del old['assembly']
        with self.assertRaisesRegex(ValueError, 'calibration integration unresolved'):
            c['validate'](old, True, 'platform-alpha')

    def test_frozen_pin_matches_original_binary_origin(self):
        root = BASE.parents[2]
        lockpath = root/'devices/e5-250ma/platform-alpha-kernel.lock.json'
        if not lockpath.exists(): self.skipTest('publication follows the contract commit')
        lock = json.loads(lockpath.read_text()); raw = (root/lock['manifest']).read_bytes()
        self.assertEqual(sha(raw), lock['manifest-sha256'])
        m = json.loads(raw)
        self.assertEqual(m['cohort-id'], lock['cohort-id'])
        original = json.loads((BASE.parent/'mt6890/cohorts/e5-runtime-1.json').read_text())
        self.assertEqual(m['assembly']['binary-artifacts'], original['artifacts'])
        for name, value in original['artifacts'].items(): self.assertEqual(m['artifacts'][name], value)
        self.assertTrue(lock['runtime-image-admission-required'])
        self.assertFalse(lock['hardware-qualified']); self.assertFalse(lock['deployment-authorised'])

    def test_corrective_alpha_has_separate_lock_source_and_memory_gate(self):
        root=BASE.parents[2]
        path=root/'devices/e5-250ma/platform-alpha-2-kernel.lock.json'
        if not path.exists(): self.skipTest('corrective publication follows the contract')
        lock=json.loads(path.read_text());raw=(root/lock['manifest']).read_bytes()
        self.assertEqual(sha(raw),lock['manifest-sha256'])
        m=json.loads(raw);old=json.loads((BASE.parent/'mt6890/cohorts/e5-alpha-1.json').read_text())
        A['validate'](m)
        self.assertEqual(m['assembly']['version'],2)
        self.assertIn(m['assembly']['boot-memory-artifact'],m['artifacts'])
        self.assertNotEqual(m['cohort-id'],old['cohort-id'])
        self.assertNotEqual(m['artifacts']['Image.gz'],old['artifacts']['Image.gz'])
        self.assertNotEqual(m['artifacts']['kernel.notes'],old['artifacts']['kernel.notes'])
        for name in ('kernel.config','Module.symvers','module-cohort.json','modules.tar.gz','features.json','kernel-runtime-calibration.dtb','kernel-runtime-calibration.dtimg','bootstrap.cpio'):
            self.assertEqual(m['artifacts'][name],old['artifacts'][name])
        self.assertEqual(m['assembly']['consumer-contracts'],old['assembly']['consumer-contracts'])
        self.assertEqual(lock['kernel-image-sha256'],m['artifacts']['Image.gz'])
        self.assertEqual(lock['runtime-kernel-notes-sha256'],m['artifacts']['kernel.notes'])
        self.assertFalse(lock['hardware-qualified']);self.assertFalse(lock['deployment-authorised'])

    def test_binary_and_runtime_obligations_cannot_drift(self):
        for change in ('binary', 'checks', 'contracts', 'evidence'):
            m = manifest()
            if change == 'binary': m['artifacts']['Image.gz'] = 'f'*64
            if change == 'checks': m['assembly']['required-runtime-checks'].pop()
            if change == 'contracts': m['features']['board-contracts']['hardware-identity']['new-policy'] = True
            if change == 'evidence': del m['artifacts'][m['assembly']['profile-artifact']]
            with self.assertRaises(ValueError): A['validate'](m)

    def fixture(self, root):
        m = manifest(); fs = root/'rootfs'; fs.mkdir(); artifact = root/'root.squashfs'
        artifact.write_bytes(b'synthetic root artifact; test fixture only')
        files = {}
        for role in A['ROLES']:
            name = 'etc/native/'+role
            p = fs/name; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(role.encode())
            files[role] = {name: sha(p.read_bytes())}
        for name, data in [('lib/firmware/mediatek/mcu.bin', b'mcu'), ('lib/firmware/regulatory.db', b'regdb'),
                           ('sbin/init', b'init'), ('sbin/mount_root', b'fstools')]:
            p = fs/name; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)
        report = {'version': 1, 'kernel-cohort-id': m['cohort-id'], 'consumer-contracts': m['assembly']['consumer-contracts'],
                  'rootfs-artifact-sha256': sha(artifact.read_bytes()), 'source-commit': 'a'*40,
                  'scbuild-job': 'fixture-only', 'architecture': 'aarch64', 'files': files,
                  'checks': {k: True for k in A['REQUIRED_CHECKS']}}
        return m, fs, artifact, report

    def test_synthetic_runtime_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            m, fs, artifact, report = self.fixture(Path(tmp))
            result = A['verify_runtime_image'](m, fs, artifact, report)
            self.assertEqual(result['stage'], 'runtime-image'); self.assertFalse(result['hardware-qualified'])
            for key, value in [('kernel-cohort-id', 'another'), ('consumer-contracts', {}),
                               ('rootfs-artifact-sha256', 'f'*64), ('source-commit', None),
                               ('checks', None), ('architecture', 'arm'), ('files', {})]:
                bad = copy.deepcopy(report); bad[key] = value
                with self.assertRaises(ValueError): A['verify_runtime_image'](m, fs, artifact, bad)
            for check in A['REQUIRED_CHECKS']:
                bad = copy.deepcopy(report); bad['checks'][check] = False
                with self.assertRaises(ValueError): A['verify_runtime_image'](m, fs, artifact, bad)

    def test_actual_files_and_calibration_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); m, fs, artifact, report = self.fixture(root)
            firmware = fs/'lib/firmware/mediatek/mcu.bin'; firmware.write_bytes(b'wrong')
            with self.assertRaisesRegex(ValueError, 'firmware payload'): A['verify_runtime_image'](m, fs, artifact, report)
            firmware.write_bytes(b'mcu')
            native = fs/'etc/native/calibration-handler'; native.write_bytes(b'drift')
            with self.assertRaisesRegex(ValueError, 'native runtime file'): A['verify_runtime_image'](m, fs, artifact, report)
            native.write_bytes(b'calibration-handler')
            out = root/'outside'; out.write_bytes(b'calibration-handler'); native.unlink(); native.symlink_to(out)
            with self.assertRaises(ValueError): A['verify_runtime_image'](m, fs, artifact, report)
            native.unlink(); native.write_bytes(b'calibration-handler')
            cal = fs/'lib/firmware/mediatek/calibration/wifi.bin'; cal.parent.mkdir()
            cal.write_bytes(b'unit secret')
            with self.assertRaisesRegex(ValueError, 'must not be embedded'): A['verify_runtime_image'](m, fs, artifact, report)
            cal.unlink(); cal.symlink_to('/tmp/caldata/wifi.bin'); A['verify_runtime_image'](m, fs, artifact, report)
            cal.unlink(); cal.symlink_to('/etc/factory-copy')
            with self.assertRaisesRegex(ValueError, 'per-boot runtime'): A['verify_runtime_image'](m, fs, artifact, report)

    def test_native_absolute_links_are_rooted_in_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); m, fs, artifact, report = self.fixture(root)
            busybox = fs/'bin/busybox'; busybox.parent.mkdir(); busybox.write_bytes(b'busybox')
            init = fs/'sbin/init'; init.unlink(); init.symlink_to('/bin/busybox')
            self.assertEqual(A['file_in'](fs, 'sbin/init'), busybox)
            # Native merged-/usr layouts must not resolve /usr against the host.
            usr = fs/'usr/lib'; usr.parent.mkdir(); (fs/'lib').rename(usr)
            (fs/'lib').symlink_to('/usr/lib')
            A['verify_runtime_image'](m, fs, artifact, report)
            cal = usr/'firmware/mediatek/calibration/wifi.bin'; cal.parent.mkdir()
            cal.write_bytes(b'unit secret')
            with self.assertRaisesRegex(ValueError, 'must not be embedded'):
                A['verify_runtime_image'](m, fs, artifact, report)

    def test_runtime_links_cannot_escape_or_loop(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); m, fs, artifact, report = self.fixture(root)
            native = fs/'etc/native/calibration-handler'; native.unlink()
            native.symlink_to('../../../outside')
            with self.assertRaisesRegex(ValueError, 'escapes root'):
                A['verify_runtime_image'](m, fs, artifact, report)
            native.unlink(); native.symlink_to('/etc/native/calibration-handler')
            with self.assertRaisesRegex(ValueError, 'symlink loop'):
                A['verify_runtime_image'](m, fs, artifact, report)

    def test_source_firmware_inventory_rejects_drift_and_new_loader(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); folder = root/'driver'; folder.mkdir(); p = folder/'a.c'; p.write_bytes(b'int driver;')
            lock = {'features': {'usb': {'source-scopes': ['driver'], 'source-count': 1,
                'inventory-sha256': A['canonical']({'driver/a.c': sha(p.read_bytes())})}}}
            self.assertTrue(F['qualify_scopes'](root, lock)['usb']['complete'])
            p.write_bytes(b'request_firmware_nowait();')
            lock['features']['usb']['inventory-sha256'] = A['canonical']({'driver/a.c': sha(p.read_bytes())})
            with self.assertRaises(ValueError): F['qualify_scopes'](root, lock)
            p.write_bytes(b'int driver;'); (folder/'new.c').write_bytes(b'int added;')
            with self.assertRaises(ValueError): F['qualify_scopes'](root, lock)
            (folder/'new.c').unlink(); p.unlink(); p.symlink_to(root/'outside.c'); (root/'outside.c').write_bytes(b'int driver;')
            with self.assertRaises(ValueError): F['qualify_scopes'](root, lock)

    def kernel_fixture(self):
        note = struct.pack('<III', 4, 20, 3)+b'GNU\0'+bytes(range(20))
        names = b'\0.shstrtab\0.notes\0'; elf = bytearray(64+3*64+len(names)+len(note))
        elf[:6] = b'\x7fELF\x02\x01'; struct.pack_into('<HH', elf, 16, 2, 183)
        struct.pack_into('<Q', elf, 40, 64); struct.pack_into('<HHH', elf, 58, 64, 3, 1)
        struct.pack_into('<IIQQQQIIQQ', elf, 128, 1, 3, 0, 0, 256, len(names), 0, 0, 1, 0)
        struct.pack_into('<IIQQQQIIQQ', elf, 192, 11, 7, 0, 4096, 256+len(names), len(note), 0, 0, 4, 0)
        elf[256:256+len(names)] = names; elf[256+len(names):] = note
        bootstrap = b'070701test cpio'; embedded = gzip.compress(bootstrap, mtime=0)
        image = gzip.compress(b'kernel'+note+embedded, mtime=0)
        system = '1000 R __start_notes\n%x R __stop_notes\n' % (4096+len(note))
        return bytes(elf), image, system, bootstrap, embedded

    def test_kernel_notes_bootstrap_actual_bytes(self):
        args = self.kernel_fixture(); notes, result = I['describe'](*args)
        self.assertEqual(result['notes-sha256'], sha(notes)); self.assertTrue(result['bootstrap-exactly-carried-by-image'])
        for index, value in [(0, args[0][:50]), (1, gzip.compress(b'another kernel')), (2, ''), (3, b'wrongbootstrap')]:
            bad = list(args); bad[index] = value
            with self.assertRaises(ValueError): I['describe'](*bad)
        bad = bytearray(args[0]); struct.pack_into('<H', bad, 16, 1)
        with self.assertRaisesRegex(ValueError, 'never a module'): I['describe'](bytes(bad), *args[1:])

if __name__ == '__main__': unittest.main()
