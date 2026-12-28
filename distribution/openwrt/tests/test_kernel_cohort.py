#!/usr/bin/env python3
"""Positive and negative checks for check-kernel-cohort.py on a synthetic cohort."""
import hashlib, importlib.util, io, json, sys, tarfile, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('ckc', HERE.parent / 'tools' / 'check-kernel-cohort.py')
ckc = importlib.util.module_from_spec(spec); spec.loader.exec_module(ckc)
CONFIG = '\n'.join(['CONFIG_%s=y' % s for s in (
    'DEVTMPFS TMPFS SQUASHFS OVERLAY_FS UNIX INET PACKET IPV6 SECCOMP MODULES MODVERSIONS '
    'NF_TABLES NF_CONNTRACK NF_NAT NFT_NAT NFT_CT NFT_FIB_INET NFT_REJECT_INET NFT_MASQ NFT_REDIR '
    'NF_FLOW_TABLE NFT_FLOW_OFFLOAD BRIDGE VLAN_8021Q IP_ADVANCED_ROUTER IP_MULTIPLE_TABLES '
    'MTD MTD_UBI MTD_UBI_BLOCK UBIFS_FS').split()] + ['CONFIG_CFG80211=m', 'CONFIG_MAC80211=m',
    'CONFIG_MT7915E=m', 'CONFIG_INITRAMFS_SOURCE=""']) + '\n'


def make(root, mutate=None):
    mod = b'\x7fELF fake module'
    files = {'Image.gz': b'image', 'kernel.config': CONFIG.encode(), 'kernel.release': b'6.12.112\n',
             'Module.symvers': b'0x1\tsym\tvmlinux\tEXPORT_SYMBOL\t\n', 'modules.builtin': b'',
             'modules.builtin.modinfo': b'builtin.license=GPL\0', 'modules.order': b'drivers/net/x.o\n'}
    cohort = {'kernel_release': '6.12.112', 'module_count': 1,
              'symvers_sha256': hashlib.sha256(files['Module.symvers']).hexdigest(),
              'modules': [{'path': 'drivers/net/x.ko', 'sha256': hashlib.sha256(mod).hexdigest(),
                           'vermagic': '6.12.112 SMP mod_unload modversions aarch64'}]}
    members = {'./drivers/net/x.ko': mod}
    if mutate:
        mutate(files, cohort, members)
    files['module-cohort.json'] = json.dumps(cohort).encode()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w:gz') as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name); info.size = len(data)
            info.uid = getattr(mutate, 'uid', 0)
            tar.addfile(info, io.BytesIO(data))
    files['modules.tar.gz'] = buf.getvalue()
    for name, data in files.items():
        (root / name).write_bytes(data)
    (root / 'SHA256SUMS').write_text(''.join(f'{hashlib.sha256(d).hexdigest()}  {n}\n' for n, d in sorted(files.items())))
    return root


def run(mutate=None, features=('base', 'router', 'storage-nand-ubi', 'wifi-mt76'), after=None):
    with tempfile.TemporaryDirectory() as d:
        root = make(Path(d), mutate)
        if after:
            after(root)
        return ckc.check(root, list(features))['findings']


cases = 0
def expect(name, findings, needle):
    global cases; cases += 1
    ok = (not findings) if needle is None else any(needle in f for f in findings)
    if not ok:
        sys.exit(f'FAIL {name}: {findings}')

expect('valid cohort', run(), None)
expect('tampered image', run(after=lambda r: (r / 'Image.gz').write_bytes(b'other')), 'Image.gz: hash mismatch')
expect('missing builtin metadata', run(after=lambda r: (r / 'modules.builtin.modinfo').unlink()), 'missing required file: modules.builtin.modinfo')
expect('tampered builtin metadata', run(after=lambda r: (r / 'modules.builtin.modinfo').write_bytes(b'other')), 'modules.builtin.modinfo: hash mismatch')
expect('wrong vermagic', run(lambda f, c, m: c['modules'][0].update(vermagic='6.12.111 SMP')), 'vermagic')
expect('undeclared module', run(lambda f, c, m: m.update({'./drivers/extra.ko': b'x'})), 'not declared')
expect('module hash', run(lambda f, c, m: m.update({'./drivers/net/x.ko': b'changed'})), 'archive hash differs')
expect('missing router option', run(lambda f, c, m: f.update({'kernel.config': CONFIG.replace('CONFIG_NFT_NAT=y', '# CONFIG_NFT_NAT is not set').encode()})), 'CONFIG_NFT_NAT=n')
expect('boot option as module', run(lambda f, c, m: f.update({'kernel.config': CONFIG.replace('CONFIG_SQUASHFS=y', 'CONFIG_SQUASHFS=m').encode()})), 'CONFIG_SQUASHFS=m')
expect('wrong symvers', run(lambda f, c, m: c.update(symvers_sha256='0' * 64)), 'not the cohort symvers')
expect('path escape', run(lambda f, c, m: m.update({'../evil.ko': b'x'})), 'unsafe')
expect('unknown feature', run(features=('base', 'no-such')), 'unknown distribution feature')
def nonroot(f, c, m): pass
nonroot.uid = 1000
expect('non-root owner', run(nonroot), 'not root')
print(f'{cases} kernel cohort admission checks passed')
