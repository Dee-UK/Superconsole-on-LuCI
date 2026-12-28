#!/usr/bin/env python3
"""Exercise real APK upgrade/downgrade in an offline extracted image, never a device.

Uses existing native APK resolution and conffile handling. Scripts/triggers are
disabled: this checks package integration, not procd or hardware acceptance.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def versions(root):
    result = {}
    for block in (root / 'lib/apk/db/installed').read_text().split('\n\n'):
        fields = dict(line.split(':', 1) for line in block.splitlines() if ':' in line)
        if 'P' in fields:
            result[fields['P']] = fields['V']
    return result


def files(root, excluded=()):
    result = {}
    for parent, dirs, names in os.walk(root, followlinks=False):
        for name in names + [d for d in dirs if (Path(parent) / d).is_symlink()]:
            p = Path(parent) / name
            rel = p.relative_to(root).as_posix()
            if rel in excluded or rel.startswith('lib/apk/') or rel in ('etc/apk/world', 'var/log/apk.log'):
                continue
            result[rel] = ('link', os.readlink(p)) if p.is_symlink() else ('file', digest(p))
    return result


def run(a):
    m = json.loads(a.manifest.read_text())
    if m['schema'] not in (1, 2) or m['kind'] != 'application-only-development-update':
        raise ValueError('not an application update fixture')
    root = a.root.resolve()
    if not root.is_relative_to(Path('/work')):
        raise ValueError('fixture root must be under the isolated worker /work')
    initial = versions(root)
    packages = m['packages']
    expected = {}
    logs = []
    with tempfile.TemporaryDirectory(prefix='apk-payload-', dir='/work') as td:
        for stage, source in [('before', a.rollback), ('after', a.updates)]:
            expected[stage] = {}
            for package in packages:
                entry = package[stage]
                if entry is None:
                    if m['schema'] != 2 or stage != 'before' or initial.get(package['name']) is not None:
                        raise ValueError('new package already installed')
                    continue
                if entry['file'] != f"{package['name']}-{entry['version']}.apk":
                    raise ValueError('APK identity differs')
                apk = source / entry['file']
                if digest(apk) != entry['sha256']:
                    raise ValueError('APK hash differs: ' + entry['file'])
                destination = Path(td) / stage / package['name']
                destination.mkdir(parents=True)
                subprocess.run([str(a.apk), 'extract', '--allow-untrusted', '--no-chown',
                                '--destination', str(destination), str(apk)], check=True)
                expected[stage].update(files(destination))
                before = package['before']
                if initial.get(package['name']) != (before['version'] if before else None):
                    raise ValueError('installed baseline differs: ' + package['name'])

        # Prove native conffile retention using an intentionally modified setting.
        config = root / 'etc/config/superconsole_cellular'
        config.write_bytes(config.read_bytes() + b'\n# offline upgrade fixture: retain local settings\n')
        preserved = {n: digest(root / n) if (root / n).is_file() else None
                     for n in m['configuration-preserved']}
        owned = set(expected['before']) | set(expected['after'])
        # Native APK keeps a modified conffile and supplies an incoming default
        # as .apk-new. Validate that exact default, rather than treating normal
        # configuration merging as an unrelated base-image modification.
        defaults = {n + '.apk-new': n for n in preserved if n in owned}
        stable = files(root, owned | set(defaults))
        world = (root / 'etc/apk/world').read_bytes()
        checks = []
        for stage, source in [('after', a.updates), ('before', a.rollback)]:
            command = [str(a.apk), '--root', str(root), '--usermode', '--arch', m['architecture'],
                       '--allow-untrusted', '--no-network', '--no-cache', '--no-scripts',
                       '--repositories-file', '/dev/null', 'add']
            command.extend(str(source / p[stage]['file']) for p in packages if p[stage])
            result = subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            logs.append(result.stdout)
            a.output.with_suffix('.log').write_text('\n'.join(logs))
            if result.returncode:
                raise RuntimeError(result.stdout)
            if stage == 'before':
                added = [p['name'] for p in packages if p['before'] is None]
                if added:
                    # --usermode is an add-only OpenWrt APK option; deletion only removes fixture-owned files.
                    remove = [x for x in command[:command.index('add')] if x != '--usermode']
                    result = subprocess.run(remove + ['del'] + added,
                                            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                    logs.append(result.stdout)
                    if result.returncode:
                        raise RuntimeError(result.stdout)
            elif a.post_upgrade_check:
                # Native child execution requires standard null stdin. Bind only
                # /dev/null in a private mount namespace; expose no modem/device
                # tree. The selectively extracted image does not contain /dev.
                dev = root / 'dev'
                if dev.is_symlink() or (dev / 'null').is_symlink():
                    raise ValueError('unexpected fixture device symlink')
                created_dev = not dev.exists()
                dev.mkdir(exist_ok=True)
                null = dev / 'null'
                created_null = not null.exists()
                if created_null:
                    null.touch()
                try:
                    result = subprocess.run(['unshare', '--user', '--map-root-user', '--net',
                        '--mount', '--propagation', 'private', '/bin/sh', '-ec',
                        'mount --bind /dev/null "$1/dev/null"; exec chroot "$1" /usr/bin/lua -',
                        'native-image-check', str(root)],
                        input=a.post_upgrade_check.read_text(), text=True,
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                finally:
                    if created_null:
                        null.unlink()
                    if created_dev:
                        dev.rmdir()
                logs.append(result.stdout)
                if result.returncode:
                    raise RuntimeError(result.stdout)
            wanted = dict(initial)
            wanted.update({p['name']: p[stage]['version'] for p in packages if p[stage]})
            if versions(root) != wanted:
                raise ValueError('unexpected package selection')
            actual = files(root)
            for rel, value in expected[stage].items():
                if rel not in preserved and actual.get(rel) != value:
                    raise ValueError('installed payload differs: ' + rel)
            for rel in owned - set(expected[stage]):
                if rel not in preserved and (root / rel).exists():
                    raise ValueError('obsolete package payload remains: ' + rel)
            pending_defaults = {}
            for rel, config_name in defaults.items():
                if rel not in actual:
                    continue
                if actual[rel] not in (expected['before'].get(config_name), expected['after'].get(config_name)):
                    raise ValueError('incoming conffile default differs: ' + rel)
                pending_defaults[rel] = actual[rel][1]
            current = files(root, owned | set(defaults))
            if current != stable:
                changed = sorted(k for k in current.keys() | stable.keys() if current.get(k) != stable.get(k))
                raise ValueError('non-product image files changed: ' + ', '.join(changed))
            if any((digest(root / n) if (root / n).is_file() else None) != h for n, h in preserved.items()):
                raise ValueError('local configuration changed')
            checks.append({'stage': 'upgrade' if stage == 'after' else 'rollback',
                           'package-versions': {p['name']: p[stage]['version'] if p[stage] else None for p in packages},
                           'payloads-exact': True, 'non-product-files-unchanged': True,
                           'configuration-preserved': True, 'native-incoming-defaults': pending_defaults})
        # Native rollback retains its explicit package selections. Restore the
        # saved world as part of the fixture's settings rollback, not the APK DB.
        (root / 'etc/apk/world').write_bytes(world)
        native_log = root / 'var/log/apk.log'
        if not native_log.is_file() or not native_log.stat().st_size:
            raise ValueError('native APK transaction log missing')
        a.output.with_suffix('.apk.log').write_bytes(native_log.read_bytes())
    a.output.write_text(json.dumps({'schema': 1, 'manifest-sha256': digest(a.manifest),
        'checks': checks, 'native-APK-operation-log-retained': True, 'base-packages': len(initial), 'scripts-executed': False,
        'device-accessed': False, 'hardware-qualified': False, 'trust-note':
        'allow-untrusted is confined to this offline fixture; no device trust policy or key is changed'}, indent=2) + '\n')
    a.output.with_suffix('.log').write_text('\n'.join(logs))
    print('PASS real native APK upgrade and rollback; exact payloads, configuration and unchanged base image')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('apk', 'root', 'manifest', 'updates', 'rollback', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--post-upgrade-check', type=Path)
    run(p.parse_args())
