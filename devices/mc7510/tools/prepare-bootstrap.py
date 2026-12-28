#!/usr/bin/env python3
"""Prepare the retained signed bootstrap on stock A; never flash, arm or reboot.

Adapted from luci-superconsole at 83a6e1f700ce1a642895208b254706702378e05f,
scripts/prepare-mc7510-bootstrap.py, blob dec7704fccf0e74fbd431a55ed80b26bffbc2aba.
The explicit tools root must be the separately admitted retained source tree.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import subprocess

BOOTSTRAP_HOME = '/data/superconsole-mc7510-bootstrap'
MARKER = b'BOOTSTRAP_PREP_EXIT=0\n'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def go(tools_root, module, *args):
    return subprocess.check_output(
        ['go', 'run', *args], cwd=tools_root / 'lib' / module,
        env=dict(os.environ, GOCACHE='/private/tmp/sc25-go-cache'), text=True)


def preflight(args):
    kit = json.loads((args.kit / 'MANIFEST.json').read_text())
    assert kit['schema'] == 1 and kit['version'] == '0.1.3'
    assert set(kit['files']) == {'ctl', 'authority.json'}
    for name, digest in kit['files'].items():
        item = args.kit / name
        assert item.is_file() and not item.is_symlink() and sha(item) == digest
    assert re.fullmatch('[0-9a-f]{64}', args.authority_sha256), 'invalid authority pin'
    assert args.authority.is_file() and not args.authority.is_symlink()
    assert sha(args.authority) == args.authority_sha256, 'authority pin differs'
    assert sha(args.kit / 'authority.json') == args.authority_sha256, 'kit authority differs'
    root = json.loads(go(args.tools_root, 'mc7510root', './cmd/sc-rootfs-capsule',
                         '-mode', 'verify', '-dir', str(args.capsule.resolve()),
                         '-authority', str((args.kit / 'authority.json').resolve())))
    assert kit['source'] == root['source'], 'kit and candidate source differ'
    profile_raw = subprocess.check_output([
        'unsquashfs', '-cat', str(args.capsule / 'rootfs-b.img'),
        'ow25/consolidated/PROFILE.json'])
    profile = json.loads(profile_raw)
    assert profile['bootstrap_kit']['source'] == kit['source'], 'profile source differs'
    assert profile['bootstrap_kit']['runner_sha256'] == kit['files']['ctl']
    assert all(profile[k] == root[k] for k in (
        'version', 'app', 'owner', 'app_manifest_sha256', 'owner_manifest_sha256')), 'profile tuple differs'
    return kit, root, profile_raw


def prepare(args, transport_factory):
    # Authenticate every local input before even constructing the transport.
    kit, root, profile_raw = preflight(args)
    os.umask(0o077)
    args.evidence.mkdir(parents=True, mode=0o700, exist_ok=False)
    link = transport_factory(args)

    def raw(label, body, timeout=120):
        command = ('(set -eu;umask 077;PATH=/usr/sbin:/usr/bin:/sbin:/bin;export PATH; '
                   + body + '); rc=$?;echo BOOTSTRAP_PREP_EXIT=$rc')
        result = link.command(command, timeout)
        (args.evidence / (label + '.private')).write_bytes(result.stdout + result.stderr)
        result.check_returncode()
        assert result.stdout.endswith(MARKER), label + ' failed; see private evidence'
        return result.stdout[:-len(MARKER)]

    h = BOOTSTRAP_HOME
    raw('kit-home', 'case " $(cat /proc/cmdline) " in *" bootslot=a "*) ;; *) exit 91;;esac; '
        'test ! -e ' + h + ';test ! -L ' + h + ';mkdir -m 700 ' + h)
    for source, dest in [('ctl', 'runner'), ('authority.json', 'authority.json')]:
        link.upload(args.kit / source, h + '/' + dest + '.new')
        raw('kit-' + dest, 'test "$(sha256sum ' + h + '/' + dest + '.new | cut -c1-64)" = '
            + kit['files'][source] + ';chmod ' + ('700' if dest == 'runner' else '600')
            + ' ' + h + '/' + dest + '.new;mv ' + h + '/' + dest + '.new ' + h + '/' + dest)
    boot = raw('boot', 'cat /proc/sys/kernel/random/boot_id').decode().strip()
    template = {'schema': 1, 'id': secrets.token_hex(32), 'serial': args.serial,
                'prepared_boot': boot, 'snapshot_sha256': '0' * 64,
                'runner_sha256': kit['files']['ctl'],
                'profile_sha256': hashlib.sha256(profile_raw).hexdigest(), 'root': root}
    (args.evidence / 'template.json').write_text(json.dumps(template))
    link.upload(args.evidence / 'template.json', h + '/template.json')
    request = raw('snapshot', 'chmod 600 ' + h + '/template.json;'
                  + h + '/runner -mode snapshot -input ' + h + '/template.json')
    (args.evidence / 'plan.json').write_bytes(request)
    plan = json.loads(request)
    assert plan['serial'] == args.serial and plan['root'] == root
    # Private rollback bytes stay on the unit. The signed digest authenticates
    # their identity; the byte limit matches Store.snapshot's 32MiB read bound.
    metadata = raw('snapshot-identity', 'test -f ' + h + '/snapshot.json;test ! -L '
                   + h + '/snapshot.json;sha256sum ' + h + '/snapshot.json;wc -c < '
                   + h + '/snapshot.json').decode().splitlines()
    assert len(metadata) == 2, 'invalid snapshot identity response'
    digest, count = metadata[0].split()[0], int(metadata[1])
    assert re.fullmatch('[0-9a-f]{64}', digest) and digest == plan['snapshot_sha256']
    assert 0 < count <= (32 << 20), 'snapshot size outside retained reader limit'
    (args.evidence / 'snapshot-receipt.json').write_text(json.dumps({
        'sha256': digest, 'bytes': count, 'retained_on_unit': True,
        'host_private_snapshot_retained': False}))
    go(args.tools_root, 'mc7510bootstrap', './cmd/sc-bootstrap', '-mode', 'sign',
       '-input', str((args.evidence / 'plan.json').resolve()), '-key', str(args.key.resolve()),
       '-output', str((args.evidence / 'ENVELOPE.json').resolve()))
    link.upload(args.evidence / 'ENVELOPE.json', h + '/ENVELOPE.json.new')
    raw('prepared', 'chmod 600 ' + h + '/ENVELOPE.json.new;mv ' + h
        + '/ENVELOPE.json.new ' + h + '/ENVELOPE.json;' + h + '/runner -mode prepare;'
        + h + '/runner -mode phase')
    return {'bootstrap_prepared': True, 'transaction': plan['id'],
            'candidate_sha256': root['image_sha256'], 'host_private_snapshot_retained': False,
            'flashed': False, 'armed': False, 'rebooted': False}


def main(argv=None):
    preliminary = argparse.ArgumentParser(add_help=False)
    preliminary.add_argument('--tools-root', type=Path, required=True)
    known, _ = preliminary.parse_known_args(argv)
    spec = importlib.util.spec_from_file_location(
        'mc7510_transport', known.tools_root / 'scripts' / 'mc7510_transport.py')
    transport = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(transport)
    parser = argparse.ArgumentParser(description=__doc__, parents=[preliminary])
    for name in ('kit', 'capsule', 'key', 'evidence', 'authority'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--authority-sha256', required=True)
    parser.add_argument('--serial', required=True)
    transport.arguments(parser)
    print(json.dumps(prepare(parser.parse_args(argv), transport.Transport)))


if __name__ == '__main__':
    main()
