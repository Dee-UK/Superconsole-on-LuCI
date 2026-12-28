"""Host-only bootstrap preflight/receipt tests; no transport or signing tools run."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

TOOL = Path(__file__).resolve().parents[1] / 'devices/mc7510/tools/prepare-bootstrap.py'
SPEC = importlib.util.spec_from_file_location('bootstrap_prepare', TOOL)
prepare = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(prepare)


class BootstrapPrepareTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.args = SimpleNamespace(kit=base / 'kit', capsule=base / 'capsule',
                                    evidence=base / 'evidence', key=base / 'key',
                                    tools_root=base / 'retained', authority=base / 'authority.json',
                                    serial='123456789012')
        self.args.kit.mkdir()
        self.args.authority.write_bytes(b'{"keys":["public-only-test"]}')
        self.args.authority_sha256 = prepare.sha(self.args.authority)
        (self.args.kit / 'authority.json').write_bytes(self.args.authority.read_bytes())
        (self.args.kit / 'ctl').write_bytes(b'retained-runner')
        self.kit = {'schema': 1, 'version': '0.1.3', 'source': 'a' * 40,
                    'files': {name: prepare.sha(self.args.kit / name)
                              for name in ('ctl', 'authority.json')}}
        self.root = dict(source=self.kit['source'], version='0.6.2', app='app', owner='owner',
                         app_manifest_sha256='b' * 64, owner_manifest_sha256='c' * 64,
                         image_sha256='d' * 64)
        self.profile = dict(self.root, bootstrap_kit={
            'source': self.kit['source'], 'runner_sha256': self.kit['files']['ctl']})
        self.private_snapshot = b'private mutable configuration MUST remain on unit'
        self.digest = hashlib.sha256(self.private_snapshot).hexdigest()
        self.commands = []
        self.link = Mock()
        self.link.command.side_effect = self.remote
        self.link.upload.side_effect = self.upload
        self.factory = Mock(return_value=self.link)

    def upload(self, source, destination):
        if destination.endswith('/template.json'):
            self.plan = json.loads(source.read_text())
            self.plan['snapshot_sha256'] = self.digest

    def remote(self, command, timeout):
        self.commands.append(command)
        if 'runner -mode snapshot' in command:
            output = json.dumps(self.plan).encode()
        elif 'wc -c' in command:
            output = f'{self.digest}  /unit/snapshot.json\n{len(self.private_snapshot)}\n'.encode()
        elif 'cat /proc/sys/kernel/random/boot_id' in command:
            output = b'test-boot\n'
        else:
            output = b''
        return subprocess.CompletedProcess([], 0, output + prepare.MARKER, b'')

    def go(self, tools_root, module, *args):
        self.assertEqual(tools_root, self.args.tools_root)
        if module == 'mc7510root':
            return json.dumps(self.root)
        self.assertEqual(module, 'mc7510bootstrap')
        Path(args[args.index('-output') + 1]).write_text('{"test_envelope":true}')
        return ''

    def run_prepare(self):
        (self.args.kit / 'MANIFEST.json').write_text(json.dumps(self.kit))
        with patch.object(prepare, 'go', side_effect=self.go), patch.object(
                prepare.subprocess, 'check_output', return_value=json.dumps(self.profile).encode()):
            return prepare.prepare(self.args, self.factory)

    def assert_preflight_refused(self):
        with self.assertRaises(AssertionError):
            self.run_prepare()
        self.factory.assert_not_called()
        self.assertFalse(self.args.evidence.exists())

    def test_authority_pin_mismatch_has_no_apply(self):
        self.args.authority_sha256 = '0' * 64
        self.assert_preflight_refused()

    def test_valid_kit_digest_cannot_replace_explicit_authority(self):
        (self.args.kit / 'authority.json').write_bytes(b'another authority')
        self.kit['files']['authority.json'] = prepare.sha(self.args.kit / 'authority.json')
        self.assert_preflight_refused()

    def test_candidate_source_mismatch_has_no_apply(self):
        self.root['source'] = 'e' * 40
        self.assert_preflight_refused()

    def test_profile_source_mismatch_has_no_apply(self):
        self.profile['bootstrap_kit']['source'] = 'e' * 40
        self.assert_preflight_refused()

    def test_profile_version_mismatch_has_no_apply(self):
        self.profile['version'] = '0.5.14'
        self.assert_preflight_refused()

    def test_existing_home_refusal_has_no_upload_or_prepare(self):
        self.link.command.return_value = subprocess.CompletedProcess(
            [], 0, b'BOOTSTRAP_PREP_EXIT=1\n', b'')
        self.link.command.side_effect = None
        with self.assertRaises(AssertionError):
            self.run_prepare()
        self.link.upload.assert_not_called()
        self.assertEqual(self.link.command.call_count, 1)

    def test_snapshot_is_verified_without_exporting_private_bytes(self):
        result = self.run_prepare()
        self.assertTrue(result['bootstrap_prepared'])
        self.assertFalse(result['host_private_snapshot_retained'])
        receipt = json.loads((self.args.evidence / 'snapshot-receipt.json').read_text())
        self.assertEqual(receipt['sha256'], self.digest)
        self.assertEqual(receipt['bytes'], len(self.private_snapshot))
        for item in self.args.evidence.iterdir():
            self.assertNotIn(self.private_snapshot, item.read_bytes())
        self.assertFalse((self.args.evidence / 'snapshot.private.json').exists())
        self.assertFalse(any('cat ' + prepare.BOOTSTRAP_HOME + '/snapshot.json' in c
                             for c in self.commands))
        self.assertTrue(any('test ! -e ' + prepare.BOOTSTRAP_HOME in c for c in self.commands))

    def test_snapshot_digest_mismatch_prevents_signing_and_prepare(self):
        original_remote = self.remote

        def different_digest(command, timeout):
            result = original_remote(command, timeout)
            if 'wc -c' in command:
                result.stdout = result.stdout.replace(self.digest.encode(), b'0' * 64)
            return result

        self.link.command.side_effect = different_digest
        with self.assertRaises(AssertionError):
            self.run_prepare()
        self.assertFalse((self.args.evidence / 'ENVELOPE.json').exists())
        self.assertFalse(any('runner -mode prepare' in c for c in self.commands))

    def test_oversize_snapshot_prevents_signing_and_prepare(self):
        original_remote = self.remote

        def oversized(command, timeout):
            result = original_remote(command, timeout)
            if 'wc -c' in command:
                result.stdout = f'{self.digest}  /unit/snapshot.json\n33554433\n'.encode() + prepare.MARKER
            return result

        self.link.command.side_effect = oversized
        with self.assertRaises(AssertionError):
            self.run_prepare()
        self.assertFalse((self.args.evidence / 'ENVELOPE.json').exists())
        self.assertFalse(any('runner -mode prepare' in c for c in self.commands))


if __name__ == '__main__':
    unittest.main()
