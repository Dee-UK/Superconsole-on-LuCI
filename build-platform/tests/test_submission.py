"""Worktree submissions use the existing controller and immutable source objects."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scbuild import cli, core
from scbuild.submission import Source


class Submission(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.repo = self.base / 'repo'
        self.repo.mkdir()
        self.run_git(self.repo, 'init', '-b', 'main')
        self.run_git(self.repo, 'config', 'user.email', 'test@example.invalid')
        self.run_git(self.repo, 'config', 'user.name', 'Test')
        self.run_git(self.repo, 'remote', 'add', 'origin', 'https://example.invalid/product.git')
        self.profile = 'devices/sample/sample.toml'
        self.recipe = 'recipes/build.sh'
        self.write(self.repo, self.recipe, '#!/bin/sh\necho main\n')
        self.write(self.repo, self.profile, '''schema = 1
[component]
id = "sample"
name = "Sample"
arch = "aarch64"
[deployment]
authorised = false
[build.kernel]
runner = "mac-qemu"
recipe = "recipes/build.sh"
inputs = [{id = "input", dest = "source"}]
''')
        self.entry = core.CatalogueEntry(id='input', sha256='a'*64, size=1,
                                         kind='source', description='test')
        self.write(self.repo, 'build-platform/catalogue.json', json.dumps(
            {'schema': 1, 'entries': [self.entry.__dict__]}))
        self.commit(self.repo)
        self.worktree = self.base / 'worktree'
        self.run_git(self.repo, 'worktree', 'add', '-b', 'feature', str(self.worktree))
        self.write(self.worktree, self.recipe, '#!/bin/sh\necho feature\n')
        self.commit(self.worktree)
        self.cfg = core.Config(home=self.base/'state', lima_home=self.base/'lima')
        self.cfg.ensure_dirs()
        core.controller_file(self.cfg).write_text(json.dumps({'repository_path': str(self.repo),
                        'origin': 'https://example.invalid/product.git'}))
        self.ctx = SimpleNamespace(cfg=self.cfg, catalogue={'input': self.entry}, environments={})
        p = patch.object(core, 'REPO_ROOT', self.repo)
        p.start()
        self.addCleanup(p.stop)

    def run_git(self, repo, *args):
        return subprocess.check_output(['git', '-C', str(repo), *args], stderr=subprocess.DEVNULL)

    def write(self, repo, name, text):
        p = repo / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def commit(self, repo):
        self.run_git(repo, 'add', '.')
        self.run_git(repo, 'commit', '-m', 'fixture')

    def source(self):
        return Source(self.cfg, self.worktree)

    def test_source_commit_and_recipe_are_distinct_from_controller(self):
        source = self.source()
        profile = source.profile(self.ctx, 'sample', 'kernel')
        snap = cli.snapshot_spec(self.ctx, profile, profile.build('kernel'), source)
        self.assertIn('echo feature', snap['recipe_text'])
        self.assertNotEqual(source.commit, self.run_git(self.repo, 'rev-parse', 'HEAD').decode().strip())
        self.assertEqual(snap['source']['commit'], source.commit)
        self.assertEqual(snap['profile_text'], source.read(self.profile))
        self.assertEqual(list(self.cfg.jobs_dir.iterdir()), [])  # reading submits no job

    def test_head_move_after_submission_does_not_change_snapshot(self):
        source = self.source()
        self.write(self.worktree, self.recipe, 'later commit')
        self.commit(self.worktree)
        self.assertIn('echo feature', source.read(self.recipe))

    def test_private_input_classification_is_retained_in_snapshot(self):
        self.entry.private = True
        for repo in (self.repo, self.worktree):
            self.write(repo, 'build-platform/catalogue.json', json.dumps(
                {'schema': 1, 'entries': [self.entry.__dict__]}))
            self.commit(repo)
        source = self.source()
        profile = source.profile(self.ctx, 'sample', 'kernel')
        snap = cli.snapshot_spec(self.ctx, profile, profile.build('kernel'), source)
        self.assertTrue(snap['inputs'][0]['private'])

    def test_dirty_tracked_worktree_refused(self):
        self.write(self.worktree, self.recipe, 'dirty')
        with self.assertRaisesRegex(core.ScbuildError, 'clean committed'):
            self.source()

    def test_untracked_worktree_refused(self):
        self.write(self.worktree, 'untracked', 'dirty')
        with self.assertRaisesRegex(core.ScbuildError, 'clean committed'):
            self.source()

    def test_clone_with_same_origin_is_not_a_worktree(self):
        clone = self.base/'clone'
        self.run_git(self.repo, 'clone', str(self.repo), str(clone))
        self.run_git(clone, 'remote', 'set-url', 'origin', 'https://example.invalid/product.git')
        with self.assertRaisesRegex(core.ScbuildError, 'registered worktree'):
            Source(self.cfg, clone)

    def test_missing_authority_refused(self):
        core.controller_file(self.cfg).unlink()
        with self.assertRaisesRegex(core.ScbuildError, 'no controller authority'):
            self.source()

    def test_worktree_cannot_become_controller(self):
        with self.assertRaisesRegex(core.ScbuildError, 'not the authorised controller'):
            Source(self.cfg, self.worktree, controller=self.worktree)

    def test_changed_origin_refused(self):
        self.run_git(self.repo, 'remote', 'set-url', 'origin', 'https://example.invalid/other.git')
        with self.assertRaisesRegex(core.ScbuildError, 'origin differs'):
            self.source()

    def test_subdirectory_refused(self):
        with self.assertRaisesRegex(core.ScbuildError, 'worktree root'):
            Source(self.cfg, self.worktree/'devices')

    def test_symlink_recipe_refused(self):
        p = self.worktree/self.recipe
        p.unlink()
        p.symlink_to('../devices/sample/sample.toml')
        self.commit(self.worktree)
        with self.assertRaisesRegex(core.ScbuildError, 'regular Git blob'):
            self.source().profile(self.ctx, 'sample', 'kernel')

    def test_path_escape_refused(self):
        with self.assertRaisesRegex(core.ScbuildError, 'invalid committed source path'):
            self.source().read('../outside')

    def test_source_cannot_redefine_catalogue_input(self):
        data = json.loads((self.worktree/'build-platform/catalogue.json').read_text())
        data['entries'][0]['sha256'] = 'b'*64
        self.write(self.worktree, 'build-platform/catalogue.json', json.dumps(data))
        self.commit(self.worktree)
        with self.assertRaisesRegex(core.ScbuildError, 'authoritative catalogue'):
            self.source().profile(self.ctx, 'sample', 'kernel')

    def test_source_cannot_redefine_environment(self):
        text = (self.worktree/self.profile).read_text().replace('runner = "mac-qemu"',
                    'runner = "native-vm"\nenv = "test-env"')
        self.write(self.worktree, self.profile, text)
        self.write(self.worktree, 'build-platform/environments/test-env/environment.toml', 'id = "test-env"\nrootfs = "other"\n')
        self.commit(self.worktree)
        self.ctx.environments['test-env'] = {'id':'test-env', 'rootfs':'original'}
        with self.assertRaisesRegex(core.ScbuildError, 'authoritative environment'):
            self.source().profile(self.ctx, 'sample', 'kernel')

    def test_existing_resource_admission_still_refuses_memory_overcommit(self):
        spec = core.BuildSpec(target='sample', kind='kernel', runner='native-vm', recipe='r',
                              resources={'mem_mb': 2000, 'disk_gb': 10})
        running = [{'target':'openwrt', 'kind':'sdk', 'id':'claude-sdk', 'runner':'native-vm',
                    'disk_gb':45, 'mem_mb':3500}]
        ok, reasons = core.admission(self.cfg, spec, running,
            core.HostFacts(free_gb=200, memory_level=50, nas_ok=True),
            core.GuestFacts(free_gb=80, mem_available_mb=4200, mem_total_mb=4903, cpus=6, running=[]), False)
        self.assertFalse(ok)
        self.assertTrue(any('guest memory' in r for r in reasons))


if __name__ == '__main__':
    unittest.main()
