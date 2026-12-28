"""Read build definitions from a registered product worktree's immutable Git objects.

This is a source reader, never a second controller. The caller retains authority,
catalogue, environments, scheduler, worker and archive implementation.
"""
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import tomllib

from . import core
from .core import ScbuildError


def git(root, *args):
    # Do not let ambient Git overrides redirect repository identity checks.
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    p = subprocess.run(['git', '-C', str(root), *args], env=env,
                       capture_output=True, check=False)
    if p.returncode:
        raise ScbuildError('source Git query failed: ' + p.stderr.decode(errors='replace')[-500:])
    return p.stdout


def safe_path(name):
    p = PurePosixPath(name)
    if not name or p.is_absolute() or '..' in p.parts or str(p) != name:
        raise ScbuildError('invalid committed source path: %r' % name)
    return name


class Source:
    def __init__(self, cfg, worktree, controller=None):
        controller = Path(controller or core.REPO_ROOT).resolve()
        authority = core.check_authority(cfg, controller)
        self.root = Path(worktree).resolve(strict=True)
        if Path(git(self.root, 'rev-parse', '--show-toplevel').decode().strip()).resolve() != self.root:
            raise ScbuildError('source must be a worktree root')
        common = Path(git(controller, 'rev-parse', '--path-format=absolute', '--git-common-dir').decode().strip()).resolve()
        source_common = Path(git(self.root, 'rev-parse', '--path-format=absolute', '--git-common-dir').decode().strip()).resolve()
        registered = {Path(x[len(b'worktree '):].decode()).resolve() for x in
                      git(controller, 'worktree', 'list', '--porcelain', '-z').split(b'\0')
                      if x.startswith(b'worktree ')}
        if common != source_common or self.root not in registered:
            raise ScbuildError('source is not a registered worktree of the authoritative repository')
        origin = git(self.root, 'remote', 'get-url', 'origin').decode().strip()
        if not authority.get('origin') or origin != authority['origin']:
            raise ScbuildError('source origin differs from controller authority')
        self.commit = git(self.root, 'rev-parse', '--verify', 'HEAD^{commit}').decode().strip()
        if git(self.root, 'status', '--porcelain', '--untracked-files=all').strip():
            raise ScbuildError('source submission requires a clean committed worktree')
        self.identity = {'repository': {'path': str(self.root), 'common_dir': str(common), 'origin': origin},
                         'commit': self.commit, 'tree': git(self.root, 'rev-parse', self.commit + '^{tree}').decode().strip(),
                         'branch': git(self.root, 'rev-parse', '--abbrev-ref', 'HEAD').decode().strip(),
                         'dirty': False}
        # Files are read only by this immutable object ID, even if HEAD subsequently moves.
        self.entries = {}
        for row in git(controller, 'ls-tree', '-rz', self.commit).split(b'\0'):
            if row:
                meta, name = row.split(b'\t', 1)
                mode, kind, oid = meta.decode().split()
                self.entries[name.decode()] = (mode, kind, oid)
        self.controller = controller

    def read(self, name):
        safe_path(name)
        mode, kind, oid = self.entries.get(name, ('', '', ''))
        if mode not in ('100644', '100755') or kind != 'blob':
            raise ScbuildError('source file missing or not a regular Git blob: ' + name)
        return git(self.controller, 'cat-file', 'blob', oid).decode('utf-8')

    def exists(self, name):
        self.read(name)
        return True

    def profile(self, ctx, target, kind):
        profiles = {}
        for name in self.entries:
            p = PurePosixPath(name)
            is_profile = ((len(p.parts) == 3 and p.parts[0] == 'devices') or
                          (len(p.parts) == 4 and p.parts[:2] == ('distribution', 'openwrt')) or
                          (len(p.parts) == 5 and p.parts[:3] == ('product', 'superconsole', 'packages')))
            if not is_profile or p.suffix != '.toml' or p.stem != p.parent.name:
                continue
            profile = core.load_profile(core.REPO_ROOT / name, text=self.read(name),
                                        recipe_exists=self.exists)
            if profile.id in profiles:
                raise ScbuildError('duplicate submitted profile: ' + profile.id)
            profiles[profile.id] = profile
        profile = core.resolve_target(profiles, target)
        spec = profile.build(kind)
        # Worktrees cannot redefine authoritative input identities or worker environments.
        catalogue = json.loads(self.read('build-platform/catalogue.json'))
        entries = {e['id']: core.CatalogueEntry(**e) for e in catalogue['entries']}
        for inp in spec.inputs:
            if inp['id'] not in ctx.catalogue or entries.get(inp['id']) != ctx.catalogue[inp['id']]:
                raise ScbuildError('submitted input differs from authoritative catalogue: ' + inp['id'])
        if spec.env:
            definition = tomllib.loads(self.read('build-platform/environments/' + safe_path(spec.env) + '/environment.toml'))
            if definition != ctx.environments.get(spec.env):
                raise ScbuildError('submitted environment differs from authoritative environment: ' + spec.env)
            rootfs = definition.get('rootfs')
            if rootfs not in ctx.catalogue or entries.get(rootfs) != ctx.catalogue[rootfs]:
                raise ScbuildError('submitted rootfs differs from authoritative catalogue: ' + str(rootfs))
        return profile
