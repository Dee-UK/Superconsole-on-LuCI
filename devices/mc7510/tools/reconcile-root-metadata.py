#!/usr/bin/env python3
"""Declared userspace-root metadata transform; never accesses a device."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def authority(path, expected, publisher_use='development'):
    assert sha(path) == expected, 'authority input hash differs'
    d = json.loads(Path(path).read_text())
    assert set(d) == {'schema', 'keys'} and d['schema'] == 1 and len(d['keys']) == 2
    ids = set()
    for key in d['keys']:
        assert set(key) == {'id', 'label', 'public_key'}
        assert key['public_key'].startswith('ed25519:')
        raw = base64.b64decode(key['public_key'][8:], validate=True)
        assert len(raw) == 32 and hashlib.sha256(raw).hexdigest() == key['id']
        ids.add(key['id'])
    publishers = {
        'development': '35cb2e659758a53f1b78b5b150f0f96b973a8a7c2eca39945dc0ae399d2d1a80',
        'production': '6eb8d5a1802c42d13a732f61917d78dfa1f2e62680ca841f5f3be29191d445ff',
    }
    assert publisher_use in publishers, 'unknown publisher purpose'
    assert ids == {publishers[publisher_use],
                   '40cf401928de679f54deb36a650c7af270f4d990eefe71ec20a01f3df526694f'}, 'unexpected publisher rotation'
    return d


def inventory(root):
    result = {}
    for p in root.rglob('*'):
        s = p.lstat()
        value = [s.st_mode, s.st_uid, s.st_gid, s.st_rdev, int(s.st_mtime)]
        if stat.S_ISLNK(s.st_mode):
            value.append(os.readlink(p))
        elif stat.S_ISREG(s.st_mode):
            value.append(sha(p))
        result[str(p.relative_to(root))] = value
    return result


def main():
    a = argparse.ArgumentParser(description=__doc__)
    for k in ('base', 'control', 'authority', 'tools', 'work', 'output'):
        a.add_argument('--' + k, type=Path, required=True)
    q = a.parse_args()
    c = json.loads(q.control.read_text())
    publisher_use = c.get('publisher_use', 'development')
    assert c['schema'] == 1 and c['version'] == {'development': '0.6.2', 'production': '0.6.3'}.get(publisher_use)
    assert len(c['source']) == 40 and all(x in '0123456789abcdef' for x in c['source'])
    assert sha(q.base) == c['base_image_sha256'] == c['plan']['image_sha256']
    authority(q.authority, c['authority_sha256'], publisher_use)
    tool = json.loads((q.tools / 'PROVENANCE.json').read_text())
    for name, digest in tool['files'].items():
        assert not Path(name).is_absolute() and '..' not in Path(name).parts
        assert sha(q.tools / name) == digest
    env = dict(os.environ, LD_LIBRARY_PATH=str(q.work / 'tool-libs'))
    q.work.mkdir(exist_ok=False)
    (q.work / 'tool-libs').mkdir()
    # Use the existing job environment's loader/libc and SDK fakeroot. The
    # retained tools' non-system compression libraries have a closed input hash.
    for p in (q.tools / 'lib').iterdir():
        if p.name not in ('libc.so.6', 'libm.so.6', 'libpthread.so.0', 'ld-linux-aarch64.so.1'):
            shutil.copy2(p, q.work / 'tool-libs' / p.name)
    def run(name, *args):
        subprocess.run([str(q.tools / 'bin' / name), *map(str, args)], env=env, check=True)
    root = q.work / 'root'
    run('unsquashfs', '-no-xattrs', '-no-progress', '-d', root, q.base)
    before = inventory(root)
    profile_path = root / 'ow25/consolidated/PROFILE.json'
    profile = json.loads(profile_path.read_text())
    plan = dict(c['plan'])
    for field in ('app', 'owner', 'app_manifest_sha256', 'owner_manifest_sha256'):
        assert profile[field] == plan[field], 'base manifest tuple differs'
    app = root / 'ow25/consolidated/app'
    owner = root / 'ow25/consolidated/owner'
    assert sha(app / 'MANIFEST') == plan['app_manifest_sha256']
    assert sha(owner / 'MANIFEST') == plan['owner_manifest_sha256']
    ctl = root / 'ow25/bootstrap/ctl'
    assert sha(ctl) == c['runner_sha256'] == profile['bootstrap_kit']['runner_sha256']
    assert profile['bootstrap_kit']['source'] == c['retained_runner_source']
    profile.update(version=c['version'], composition_source=c['source'],
                   owner_bundle_sha256=sha(app / 'matched-owner/owner.tar'))
    profile['bootstrap_kit'].update(source=c['source'], retained_runner_source=c['retained_runner_source'])
    profile_path.write_text(json.dumps(profile, indent=2) + '\n')
    auth_path = root / 'ow25/bootstrap/authority.json'
    auth_path.write_bytes(q.authority.read_bytes())
    assert sha(auth_path) == c['authority_sha256']
    for p in (profile_path, auth_path):
        os.utime(p, (1796256000, 1796256000))
    after = inventory(root)
    changes = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
    assert changes == ['ow25/bootstrap/authority.json', 'ow25/consolidated/PROFILE.json'], changes
    q.output.mkdir(parents=True, exist_ok=True)
    image = q.output / 'rootfs-b.img'
    assert not image.exists()
    run('mksquashfs', root, image, '-noappend', '-no-progress', '-no-xattrs',
        '-comp', 'xz', '-b', '262144', '-mkfs-time', '1796256000', '-processors', '2')
    assert image.stat().st_size < plan['partition_bytes']
    with image.open('r+b') as f:
        f.truncate(plan['partition_bytes'])
    readback = q.work / 'readback'
    run('unsquashfs', '-no-xattrs', '-no-progress', '-d', readback, image)
    assert inventory(readback) == after, 'complete image readback differs'
    plan.update(version=c['version'], source=c['source'], image_sha256=sha(image))
    (q.output / 'PLAN.json').write_text(json.dumps(plan, indent=2) + '\n')
    shutil.copy2(profile_path, q.output / 'PROFILE.json')
    kit = q.output / 'bootstrap-kit'
    kit.mkdir()
    shutil.copy2(ctl, kit / 'ctl')
    shutil.copy2(auth_path, kit / 'authority.json')
    manifest = dict(schema=1, version='0.1.3', source=c['source'],
                    retained_runner_source=c['retained_runner_source'],
                    files={n: sha(kit / n) for n in ('ctl', 'authority.json')})
    (kit / 'MANIFEST.json').write_text(json.dumps(manifest, indent=2) + '\n')
    (q.output / 'reconciliation.json').write_text(json.dumps(dict(
        schema=1, source=c['source'], base_image_sha256=sha(q.base), image_sha256=sha(image),
        changed_paths=changes, nodes=len(after), complete_image_readback=True,
        runner_unchanged=True, app_unchanged=True, owner_unchanged=True,
        private_signing_key_input=False, device_accessed=False), indent=2) + '\n')


if __name__ == '__main__':
    main()
