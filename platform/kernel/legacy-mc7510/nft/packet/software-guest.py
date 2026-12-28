#!/usr/bin/env python3
"""Verify and replay the existing archived native Linux software fixture only."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import runpy
import stat
import struct
import subprocess

BASE = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
COMMENT_CURRENT = b'/* Module-owned state: the retained host has no embedded nftables state. */'
COMMENT_HISTORICAL = b'/* Module-owned namespace state. The host kernel has no embedded nft state. */'
BRIDGE_ENTRY = b'\n# Offline namespace/inet bridge reference.\nobj-m += sc_nft_bridge/\n'
MODULE = runpy.run_path(str(BASE.parent/'link-reference-modules.py'))


def cpio(raw):
    if len(raw) > 64*1024*1024: raise ValueError('software fixture initramfs exceeds bound')
    pos = 0; entries = {}
    while pos+110 <= len(raw):
        head = raw[pos:pos+110]
        if head[:6] != b'070701' or not re.fullmatch(b'[0-9a-fA-F]{104}', head[6:]):
            raise ValueError('bounded newc fixture required')
        fields = [int(head[6+n*8:14+n*8], 16) for n in range(13)]
        mode, size, namesize = fields[1], fields[6], fields[11]
        start = pos+110
        if not 1 <= namesize <= 512 or start+namesize > len(raw) or fields[12]:
            raise ValueError('invalid fixture name/checksum')
        name = raw[start:start+namesize]
        if name[-1:] != b'\0' or b'\0' in name[:-1]: raise ValueError('invalid fixture filename')
        name = name[:-1].decode('ascii')
        begin = (start+namesize+3) & ~3; end = begin+size; following = (end+3) & ~3
        if following > len(raw) or any(raw[start+namesize:begin]) or any(raw[end:following]):
            raise ValueError('invalid fixture payload/padding')
        if name == 'TRAILER!!!':
            if size or any(raw[following:]): raise ValueError('trailing fixture payload')
            return entries
        path = PurePosixPath(name)
        if (not path.parts or path.is_absolute() or '..' in path.parts or str(path) != name or name in entries
                or len(entries) >= 128 or fields[4] != 1 or fields[9] or fields[10]):
            raise ValueError('unsafe/duplicate fixture path or link/device')
        if stat.S_ISDIR(mode):
            if size: raise ValueError('directory fixture payload')
            entry = {'type': 'directory', 'mode': mode}
        elif stat.S_ISREG(mode):
            entry = {'type': 'file', 'mode': mode, 'bytes': size, 'sha256': sha(raw[begin:end])}
        else:
            raise ValueError('only regular files and directories in this fixture')
        entries[name] = entry; pos = following
    raise ValueError('missing complete fixture trailer')


def replace_member(raw, name, payload):
    """Replace one existing regular-file payload, retaining all other bytes."""
    entries = cpio(raw)
    if name not in entries or entries[name]['type'] != 'file' or len(payload) > 64*1024*1024:
        raise ValueError('bounded existing regular fixture member required')
    pos = 0
    while pos+110 <= len(raw):
        head = raw[pos:pos+110]; size = int(head[54:62],16); namesize = int(head[94:102],16)
        start = (pos+110+namesize+3)&~3; end = (start+size+3)&~3
        current = raw[pos+110:pos+110+namesize-1].decode('ascii')
        if current == name:
            changed = bytearray(raw[:pos]+head[:54]+f'{len(payload):08x}'.encode()+head[62:]+raw[pos+110:start])
            changed.extend(payload); changed.extend(bytes((-len(changed))%4)); changed.extend(raw[end:])
            expected = dict(entries)
            expected[name] = {**entries[name],'bytes':len(payload),'sha256':sha(payload)}
            if cpio(changed) != expected: raise ValueError('unrelated fixture member changed')
            return bytes(changed),raw[start:start+size]
        pos = end
    raise ValueError('existing fixture member absent')


def namespace_offset(raw):
    """Read the used namespace view, not a whole structure or vermagic guess."""
    sections = MODULE['CORE']['ELF']['sections'](raw)
    exported = MODULE['CORE']['EXPORTS']['exports'](raw)['sc_nft_pernet']
    text = sections[exported['section']]; start = exported['section-offset']
    if start < 0 or start+20 > len(text): raise ValueError('bounded namespace accessor required')
    words = struct.unpack_from('<5I',text,start)
    if (words[0]&0x9f00001f != 0x90000001 or words[1]&0xffc003ff != 0xb9400021
            or words[2]&0xffc003ff != 0xf9400000 or words[3:] != (0xf8615800,0xd65f03c0)):
        raise ValueError('unrecognized native namespace accessor')
    return ((words[2]>>10)&4095)*8


def namespace_compatible(original, candidate):
    offsets = {'original':namespace_offset(original),'candidate':namespace_offset(candidate)}
    if offsets['original'] != offsets['candidate']:
        raise ValueError('software fixture namespace view differs: '+str(offsets)+'; matching source profile required')
    return offsets


def stage_core(fixture, release, output, lock):
    """Reuse the exact guest with a manifest-selected core; retain fault-test sets."""
    report = verify(fixture,lock)
    source = MODULE
    manifest_raw = (release/'manifest.json').read_bytes(); manifest = json.loads(manifest_raw)
    module = source['release_artifact'](release,manifest,'nf_tables.ko').read_bytes()
    _,_,info = source['CORE']['ELF']['unversioned_module'](module)
    original = (fixture/'initrd.private.cpio').read_bytes()
    changed,old = replace_member(original,'modules/nf_tables.ko',module)
    old_info = source['CORE']['ELF']['metadata'](source['CORE']['ELF']['sections'](old))
    if (info['name'] != ['nf_tables'] or info['vermagic'] != old_info['vermagic']
            or info.get('depends') != old_info.get('depends')):
        raise ValueError('software fixture core identity/vermagic/dependencies differ; never force loading')
    namespace = namespace_compatible(old,module)
    if output.exists(): raise ValueError('preserve earlier staged software fixture')
    output.write_bytes(changed)
    if (fixture/'initrd.private.cpio').read_bytes() != original:
        raise ValueError('original software fixture changed')
    return {**report,'reference-id':'mc7510-current-core-native-software-replay.1',
            'source-build-id':manifest['build_id'],'source-manifest-sha256':sha(manifest_raw),
            'current-core-sha256':sha(module),'original-core-sha256':sha(old),
            'staged-initramfs-sha256':sha(changed),'only-replaced-member':'modules/nf_tables.ko',
            'all-other-fixture-members-modes-and-original-inputs-preserved':True,
            'original-fault-injection-set-and-init-retained':True,
            'module-vermagic-and-dependencies-equal-original':True,
            'used-namespace-accessor-offsets':namespace,
            'candidate-module-staged':True,'newly-compiled-target-objects-loaded':False,
            'loading-scope':'Existing isolated software Linux fixture only; no signed target operation'}


def align_source(raw, pin):
    if sha(raw) != pin['current-after']: raise ValueError('current source observation differs')
    kind = pin['alignment']
    if kind == 'identity': normalized = raw
    elif kind == 'api-comment-only':
        if raw.count(COMMENT_CURRENT) != 1: raise ValueError('namespace comment anchor differs')
        normalized = raw.replace(COMMENT_CURRENT, COMMENT_HISTORICAL)
    elif kind == 'external-bridge-build-entry': normalized = raw+BRIDGE_ENTRY
    else: raise ValueError('unreviewed source alignment')
    if sha(normalized) != pin['historical-after']: raise ValueError('historical source observation differs')


def verify(root, lock):
    image = (root/'software-Image.private').read_bytes(); archive = (root/'initrd.private.cpio').read_bytes()
    if (len(image) != lock['software-Image-bytes'] or sha(image) != lock['software-Image-sha256']
            or image[56:60] != b'ARMd' or sha(archive) != lock['original-initramfs-sha256']):
        raise ValueError('exact existing software guest inputs required')
    entries = cpio(archive)
    if entries != lock['original-initramfs-entries']: raise ValueError('fixture member identities/modes differ')
    for name, pin in lock['recorded-source-stage-alignment'].items():
        path = root/'audit-source'/name
        if path.is_symlink(): raise ValueError('source observation symlink refused')
        align_source(path.read_bytes(), pin)
    return {'version': 1, 'scope': 'Exact existing software fixture and eighteen recorded source-stage postimages',
            'software-Image-sha256': sha(image), 'initramfs-sha256': sha(archive),
            'original-initramfs-members-verified': len(entries),
            'recorded-source-postimages-aligned': len(lock['recorded-source-stage-alignment']),
            'alignment-exceptions': ['One namespace comment only', 'External instead of in-tree NAT bridge build entry'],
            'whole-current-source-tree-equivalence-claimed': False,
            'newly-compiled-target-objects-loaded': False, 'physical-target-accessed': False}


def validate_log(log, lock):
    if (any(log.count(n) != 1 for n in lock['pass-markers']) or
            any(n in log for n in ['NS54_REFERENCE_FAIL', 'WARNING:', 'BUG:', 'Oops:', 'Kernel panic']) or
            log.count('NS54_CONCAT_INTERVAL_KERNEL_ACCEPTED') != 1):
        raise ValueError('existing software fixture replay failed')
    counts = re.findall(r'PIPAPO_FAULT_COUNTS ([^\n]+)', log)
    if counts != lock['fault-counts']: raise ValueError('fault sweep/finalization counts differ')
    return counts


def replay_receipt(report, lock, log, launcher):
    counts = validate_log(log, lock)
    framework = Path('/Applications/UTM.app/Contents/Frameworks/qemu-aarch64-softmmu.framework/Versions/A/qemu-aarch64-softmmu')
    return {**report, 'reference-id': 'mc7510-existing-native-nft-software-replay.1',
            'observed-date': datetime.now(timezone.utc).date().isoformat(), 'software-Linux-booted': True,
            'existing-fixture-replayed-with-original-parameters': True,
            'new-persistent-VM-or-build-environment-created': False,
            'pass-markers': lock['pass-markers'], 'fault-counts': counts,
            'guest-log-sha256': sha(log.encode()),
            'emulator-framework-sha256': sha(framework.read_bytes()), 'launcher-sha256': sha(launcher.read_bytes()),
            'signed-MC7510-kernel-or-modules-changed': False,
            'vendor-ABI-or-hardware-lifetimes-qualified': False, 'full-fw4-qualified': False,
            'new-target-module-admission': False, 'deployment-authorised': False}


def replay(a):
    lock = json.loads((BASE/'software-guest.lock.json').read_text())
    report = verify(a.fixture,lock) if not a.core_release else None
    out = a.out.resolve(); out.mkdir(parents=True, exist_ok=False)
    initrd = a.fixture/'initrd.private.cpio'
    if a.core_release:
        initrd = out/'current-core.initrd.cpio'
        report = stage_core(a.fixture,a.core_release,initrd,lock)
        (out/'software-guest-stage.json').write_text(json.dumps(report,indent=2)+'\n')
    command = ['nice', '-n', '15', str(a.launcher.resolve()), '-machine', 'virt,gic-version=2',
               '-accel', 'tcg', '-cpu', 'cortex-a57', '-m', '512', '-smp', '2', '-nic', 'none',
               '-nographic', '-monitor', 'none', '-serial', 'stdio',
               '-kernel', str((a.fixture/'software-Image.private').resolve()),
               '-initrd', str(initrd.resolve()),
               '-append', 'earlycon=pl011,0x9000000 console=ttyAMA0 loglevel=8 panic=-1 slub_debug=FZP']
    with (out/'guest.log').open('wb') as log:
        process = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=180)
    if process.returncode: raise ValueError('existing fixture replay returned failure; retain log')
    log = (out/'guest.log').read_text()
    try:
        report = replay_receipt(report,lock,log,a.launcher)
    except ValueError:
        missing = sorted(set(re.findall(r'^nf_tables: Unknown symbol (\w+) ',log,re.M)))
        (out/'software-guest-failure.json').write_text(json.dumps({**report,
            'scope':'Software fixture rejected; not native MC7510 failure or lifetime qualification',
            'guest-log-sha256':sha(log.encode()),'missing-software-kernel-imports':missing,
            'current-module-entry-qualified':False,'original-fixture-and-signed-target-unchanged':True,
            'hardware-accessed':False,'full-fw4-qualified':False},indent=2)+'\n')
        raise
    if a.core_release:
        report['reference-id'] = 'mc7510-current-core-native-software-replay.1'
        report['newly-compiled-target-objects-loaded'] = True
        report['fixture-contents'] = 'Original kernel/init/fault-test modules; only the manifest-selected current core substituted'
    (out/'software-guest-replay.json').write_text(json.dumps(report, indent=2)+'\n')
    print('PASS existing Linux nft fixture'+(' with manifest-selected current core' if a.core_release else '')+'; no physical target operation')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['fixture', 'launcher', 'out']: parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--core-release',type=Path,help='native source release manifest selecting nf_tables.ko for this isolated software fixture only')
    replay(parser.parse_args())
