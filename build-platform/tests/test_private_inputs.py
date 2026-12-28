"""Owner-only private CAS staging; no real key, NAS, VM or device required."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from scbuild import cli, core

spec = importlib.util.spec_from_file_location('private_guest', BASE / 'guest/scbuild-guest.py')
guest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guest)


class PrivateInputs(unittest.TestCase):
    def test_job_stages_private_file_inside_owner_only_directory(self):
        content = b'non-secret private staging fixture'
        sha = hashlib.sha256(content).hexdigest()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cache = root / 'cache' / sha[:2] / sha
            cache.parent.mkdir(parents=True)
            cache.write_bytes(content)
            cache.with_name(sha + '.verified').write_text('verified')
            tool = root / 'tools' / 'fixture'
            tool.mkdir(parents=True)
            (tool / 'READY').write_text(json.dumps({'tar_sha256': 'fixture'}))
            job = root / 'job'
            job.mkdir()
            (job / 'job.json').write_text(json.dumps({'env': 'fixture', 'env_sha256': 'fixture', 'inputs': [
                {'id': 'private-fixture', 'sha256': sha, 'dest': 'signing', 'name': 'private.pem', 'private': True},
                {'id': 'stop-before-execution', 'sha256': '0' * 64}]}))
            with patch.object(guest, 'CAS', root / 'cache'), patch.object(guest, 'TOOLCHAINS', root / 'tools'), patch.object(guest.os, 'setpgrp'), patch.object(guest.sys, 'stdout', io.StringIO()):
                self.assertEqual(guest.run_job(job), 71)
            staged = job / 'work/signing/private.pem'
            self.assertEqual(staged.read_bytes(), content)
            self.assertEqual(stat.S_IMODE(staged.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(staged.parent.stat().st_mode), 0o700)

    def test_guest_private_bytes_are_restricted_during_and_after_ingest(self):
        content = b'non-secret private-input fixture'
        sha = hashlib.sha256(content).hexdigest()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            class Observe(io.BytesIO):
                def read(self, *args):
                    for part in root.rglob('*.partial.*'):
                        self_mode = stat.S_IMODE(part.stat().st_mode)
                        if self_mode != 0o600:
                            raise AssertionError(self_mode)
                    return super().read(*args)
            with patch.object(guest, 'CAS', root), patch.object(guest.sys, 'stdin', SimpleNamespace(buffer=Observe(content))):
                guest.cas_put(sha, private=True)
            p = root / sha[:2] / sha
            self.assertEqual(p.read_bytes(), content)
            self.assertEqual(stat.S_IMODE(p.stat().st_mode), 0o400)

    def test_public_guest_objects_keep_existing_permissions(self):
        content = b'public source fixture'
        sha = hashlib.sha256(content).hexdigest()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with patch.object(guest, 'CAS', root), patch.object(guest.sys, 'stdin', SimpleNamespace(buffer=io.BytesIO(content))):
                guest.cas_put(sha)
            self.assertEqual(stat.S_IMODE((root / sha[:2] / sha).stat().st_mode), 0o444)

    def test_cached_mac_private_input_is_restricted(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = core.Config(home=Path(td), lima_home=Path(td) / 'lima')
            entry = core.CatalogueEntry(id='private-fixture', sha256='a' * 64, size=1, kind='fixture', description='fixture', private=True)
            p = cfg.home / 'cache/cas/aa' / entry.sha256
            p.parent.mkdir(parents=True)
            p.write_bytes(b'x')
            (p.parent / (entry.sha256 + '.verified')).write_text('verified')
            self.assertEqual(cli.stage_to_mac(SimpleNamespace(cfg=cfg), entry), p)
            self.assertEqual(stat.S_IMODE(p.stat().st_mode), 0o400)

    def test_cached_vm_private_input_is_restricted_without_transferring(self):
        entry = core.CatalogueEntry(id='private-fixture', sha256='a' * 64, size=1, kind='fixture', description='fixture', private=True)
        vm = SimpleNamespace(agent=Mock(return_value={'present': True}), sh=Mock())
        self.assertEqual(cli.stage_to_vm(SimpleNamespace(vm=vm), entry), 'cached')
        vm.sh.assert_called_once_with('chmod 400 /build/cache/cas/aa/' + 'a' * 64)


if __name__ == '__main__':
    unittest.main()
