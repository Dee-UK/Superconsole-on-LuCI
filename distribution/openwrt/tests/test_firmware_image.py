#!/usr/bin/env python3
"""check-firmware-image.py: assembled-image admission on synthetic artifacts (a minimal UBI
writer laid out as ubinize does, the real boot framer, a fake cohort and root tree).
Positive case plus one refusal per class of defect. The real ubinize image is checked by
the distribution build itself."""
import importlib.util
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

H = Path(__file__).resolve().parent
ROOT = H.parents[2]
TOOL = H.parent / 'tools/check-firmware-image.py'
s = importlib.util.spec_from_file_location('b', H.parent / 'targets/common/android_bootimg_v2.py')
b = importlib.util.module_from_spec(s)
s.loader.exec_module(b)
PEB, PAGE = 262144, 4096
LEB = PEB - 2 * PAGE


def crc(d):
    return zlib.crc32(d) ^ 0xFFFFFFFF


def ec_hdr(seq):
    h = struct.pack('>IB3xQIII32x', 0x55424923, 1, 0, PAGE, 2 * PAGE, seq)
    return h + struct.pack('>I', crc(h))


def vid_hdr(vtype, vol, lnum, dsize, used, dcrc):
    h = struct.pack('>IBBBBII4xIIII4xQ12x', 0x55424921, 1, vtype, 0, 0, vol, lnum, dsize, used, 0, dcrc, lnum)
    return h + struct.pack('>I', crc(h))


def peb(seq, vid=None, data=b''):
    p = bytearray(b'\xff' * PEB)
    p[:64] = ec_hdr(seq)
    if vid:
        p[PAGE:PAGE + 64] = vid
        p[2 * PAGE:2 * PAGE + len(data)] = data
    return bytes(p)


def vtbl(vols):
    t = b''
    for i in range(128):
        v = vols.get(i)
        if v:
            name = v['name'].encode()
            r = struct.pack('>IIIBBH', v['resv'], 1, 0, v['type'], 0, len(name)) + name.ljust(128, b'\0') \
                + bytes([v.get('flags', 0)]) + b'\0' * 23
        else:
            r = b'\0' * 168
        t += r + struct.pack('>I', crc(r))
    return t


def ubi(root, seq=7, vols=None, corrupt_leb=False, one_layout=False):
    n = -(-len(root) // LEB)
    vols = vols or {0: {'name': 'rootfs', 'type': 2, 'resv': n},
                    1: {'name': 'rootfs_data', 'type': 1, 'resv': 256 - 4 - 80 - n}}
    t = vtbl(vols)
    out = [peb(seq, vid_hdr(1, 0x7FFFEFFF, c, 0, 0, 0), t) for c in range(1 if one_layout else 2)]
    for l in range(n):
        d = root[l * LEB:(l + 1) * LEB]
        c = crc(d) ^ (1 if corrupt_leb and l == 0 else 0)
        out.append(peb(seq, vid_hdr(2, 0, l, len(d), n, c), d))
    out += [peb(seq) for _ in range(6)]
    return b''.join(out)


CONTRACT = ROOT / 'devices/e5-250ma/image.toml'
STORAGE = json.loads((ROOT / 'platform/kernel/mt6890/cohorts/e5-alpha-2.json').read_text())['storage']
CAL = 'mediatek/calibration/wifi-2g.bin\0mediatek/calibration/wifi-5g.bin'
def squash(n):
    """A SquashFS-shaped root of n bytes: magic and bytes_used as OpenWrt's -nopad image."""
    r = bytearray(os.urandom(n))
    r[:4] = b'hsqs'
    struct.pack_into('<Q', r, 40, n)
    return bytes(r)


def pad(r, align=4096):
    return r + b'\0' * (-len(r) % align)


root = squash(LEB * 2 + 1234)          # not a sector multiple, like candidate 2's 8,823,994
kernel, dt = os.urandom(9000), bytes.fromhex('d7b7ab1e') + CAL.encode() + os.urandom(500)
HDR = dict(board='mt6890', cmdline='bootopt=64S3,32N2,64N2', base=0x40000000, kernel_offset=0x80000,
           ramdisk_offset=0x1000000, second_offset=0xf00000, tags_offset=0x2f00000,
           dtb_offset=0x1f00000, os_version=0x20000, page=2048)


def boot(k=kernel, d=dt, **o):
    h = dict(HDR, **o)
    return b.pack(k, d, h['board'], h['cmdline'], h['base'], h['kernel_offset'], h['ramdisk_offset'],
                  h['second_offset'], h['tags_offset'], h['dtb_offset'], h['os_version'], h['page'])


def tree(base):
    t = base / 'tree'
    for src, rel in [(ROOT / 'distribution/openwrt/feed/system/unit-identity/files', '.'),
                     (ROOT / 'devices/e5-250ma/base-files', '.')]:
        shutil.copytree(src, t / rel, dirs_exist_ok=True)
    (t / 'lib/functions').mkdir(parents=True, exist_ok=True)
    (t / 'lib/functions/caldata.sh').write_text('caldata_sysfsload_from_file() { :; }\n')
    (t / 'etc/hotplug.json').write_text('[["if",["has","FIRMWARE"],[["exec","/sbin/hotplug-call","%SUBSYSTEM%"],["load-firmware","/lib/firmware"]]]]\n')
    for f in ('sbin/mount_root', 'lib/preinit/80_mount_root'):
        (t / f).parent.mkdir(parents=True, exist_ok=True)
        (t / f).write_text('')
    return t


KCONFIG = 'CONFIG_MTD_UBI=y\nCONFIG_MTD_UBI_BEB_LIMIT=20\n# CONFIG_MTD_UBI_FASTMAP is not set\n'


def run(boot_img=None, ubi_img=None, squash=root, mutate=None, storage=None, kconfig=KCONFIG):
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        co = d / 'cohort'
        co.mkdir()
        (co / 'Image.gz').write_bytes(kernel)
        (co / 'k.dtimg').write_bytes(dt)
        (co / 'kernel.config').write_text(kconfig)
        (d / 'm.json').write_text(json.dumps({'cohort-id': 'test', 'device-tree': {'artifacts': ['k.dtb', 'k.dtimg']},
                                              'storage': storage or STORAGE}))
        (d / 'boot').write_bytes(boot_img or boot())
        (d / 'ubi').write_bytes(ubi_img or ubi(pad(root)))
        (d / 'sq').write_bytes(squash)
        t = tree(d)
        if mutate:
            mutate(t)
        r = subprocess.run([sys.executable, '-I', str(TOOL), '--contract', str(CONTRACT), '--cohort', str(co),
                            '--cohort-manifest', str(d / 'm.json'), '--boot', str(d / 'boot'), '--ubi', str(d / 'ubi'),
                            '--squashfs', str(d / 'sq'), '--rootfs-tree', str(t), '--product', str(ROOT),
                            '--output', str(d / 'r.json')], capture_output=True, text=True)
        return r.returncode, json.loads((d / 'r.json').read_text())


n = 0


def expect(rc_rep, want, name):
    global n
    n += 1
    rc, rep = rc_rep
    f = rep['findings']
    if want is None:
        assert rc == 0 and not f, (name, f)
    else:
        assert rc == 1 and any(want in x for x in f), (name, f)


rc, rep = run()
expect((rc, rep), None, 'valid candidate admitted')
assert rep['ubi']['layout']['unallocated_pebs'] == 0 and rep['ubi']['layout']['kernel_bad_peb_reserve'] == 80 and rep['ubi']['static_bytes'] == len(pad(root)) and rep['ubi']['static']['block_visible_bytes'] >= len(root) and rep['rootfs']['calibration']['served_by_profile'] == CAL.split('\0')
expect(run(boot_img=boot(cmdline='console=ttyS0')), 'boot: header', 'header differs')
expect(run(boot_img=boot(k=os.urandom(9000))), 'kernel differs', 'kernel not the cohort')
expect(run(boot_img=boot(d=os.urandom(600))), 'DT image differs', 'DT image not the cohort')
expect(run(ubi_img=ubi(pad(root), corrupt_leb=True)), 'data CRC invalid', 'static LEB CRC')
expect(run(ubi_img=ubi(pad(root), one_layout=True)), 'two identical copies', 'layout volume copies')
expect(run(ubi_img=ubi(pad(root), vols={0: {'name': 'rootfs', 'type': 1, 'resv': 3},
                                   1: {'name': 'rootfs_data', 'type': 1, 'resv': 4, 'flags': 1}})),
       'volume 0 is', 'rootfs not static')
expect(run(squash=squash(len(root))), 'does not begin with the distribution SquashFS', 'static root not the SquashFS')
big = squash(35045376 + 1)
expect(run(ubi_img=ubi(big), squash=big), 'exceeds the maximum', 'root above bootstrap maximum')
# Static-volume alignment (candidate 2 defect, 29 Nov): an unpadded -nopad root.
expect(run(ubi_img=ubi(root)), 'not a whole number of 512-byte sectors', 'unpadded static root (sector)')
expect(run(ubi_img=ubi(root)), 'block-visible capacity', 'unpadded static root (visible capacity)')
odd = squash(LEB * 2 + 512 * 7)        # sector multiple but not page aligned
expect(run(ubi_img=ubi(odd), squash=odd), 'not aligned to 4096', 'static root not page aligned')
expect(run(ubi_img=ubi(pad(root)[:-1] + b'\1')), 'padding is not zero', 'non-zero padding')
expect(run(ubi_img=ubi(pad(root) + b'\0' * 4096)), 'exceeds the minimum', 'over-padded static root')
short = bytearray(root)
struct.pack_into('<Q', short, 40, len(root) + 4096)
expect(run(ubi_img=ubi(pad(bytes(short))), squash=bytes(short)), 'bytes_used', 'SquashFS larger than the artifact')
expect(run(storage=dict(STORAGE, **{'max-root-bytes': 1 << 24})), 'cohort storage contract differs', 'bootstrap maximum not the contract')
# UBI layout and bad-PEB reserve (candidate 2: autoresize let the stock control kernel keep 8, not 80).
NR = -(-len(pad(root)) // LEB)
expect(run(ubi_img=ubi(pad(root), vols={0: {'name': 'rootfs', 'type': 2, 'resv': NR},
                                        1: {'name': 'rootfs_data', 'type': 1, 'resv': 5, 'flags': 1}})),
       'carries autoresize', 'autoresize rootfs_data (candidate 2/3a image)')
expect(run(ubi_img=ubi(pad(root), vols={0: {'name': 'rootfs', 'type': 2, 'resv': NR},
                                        1: {'name': 'rootfs_data', 'type': 1, 'resv': 256 - 4 - 8 - NR}})),
       'not the', 'rootfs_data takes the bad-PEB reserve (8 left, as installed on 29 Nov)')
expect(run(kconfig='CONFIG_MTD_UBI_BEB_LIMIT=2\n'), 'differs from the cohort kernel', 'reserve not the kernel limit')
expect(run(kconfig=''), 'no CONFIG_MTD_UBI_BEB_LIMIT', 'kernel limit unknown')
expect(run(kconfig=KCONFIG + 'CONFIG_MTD_UBI_FASTMAP=y\n'), 'fastmap', 'fastmap not budgeted')
expect(run(squash=b'\0' * len(root), ubi_img=ubi(pad(b'\0' * len(root)))), 'not a SquashFS 4 image', 'root not SquashFS')
expect(run(mutate=lambda t: (t / 'etc/hotplug.d/firmware/10-unit-calibration').write_text('#\n')),
       'differs from the tested source', 'installed calibration handler not the tested one')
expect(run(mutate=lambda t: (t / 'lib/functions/caldata.sh').unlink()), 'caldata loader', 'caldata missing')
expect(run(mutate=lambda t: (t / 'sbin/mount_root').unlink()), 'fstools', 'fstools missing')
expect(run(mutate=lambda t: (t / 'etc/hotplug.json').write_text('[]')), 'hotplug-call', 'firmware hotplug not wired')
def ship(t):
    (t / 'lib/firmware/mediatek/calibration').mkdir(parents=True)
    (t / 'lib/firmware/mediatek/calibration/wifi-2g.bin').write_bytes(b'x')


expect(run(mutate=ship), 'bypasses runtime validation', 'calibration file shipped in the image')
print(f'{n} firmware image admission checks passed')

# Exercise both actual eMMC handoffs with the same small synthetic root.
import runpy
import tomllib
check_emmc = runpy.run_path(str(TOOL))['check_emmc']
for device in ('er701', 'y5-210mu'):
    contract = tomllib.loads((ROOT / 'devices' / device / 'image.toml').read_text())
    header = contract['boot']['header']
    seed = contract['root'].get('lk_root_seed', '')
    blob = ('root=' + seed + ' rootwait').encode()
    raw = b.pack(kernel, blob, header['board'], header['cmdline'], header['base'],
                 **{k + '_offset': v for k, v in header['offsets'].items()},
                 os_version=header['os_version'], page=header['page'])
    ok, parsed, _ = b.reproduce(raw, header['offsets']['kernel'])
    assert ok and parsed['base'] == header['base'] and parsed['offsets'] == header['offsets']
    aligned = (len(root) + 65535) // 65536 * 65536
    image = root.ljust(aligned, b'\xff') + bytes.fromhex('deadc0de')
    errors = []
    check_emmc(image, root, contract, blob, errors)
    assert not errors, errors
    check_emmc(image[:-1], root, contract, blob, errors)
    assert any('marker' in e for e in errors)
    errors.clear()
    header['cmdline'] += ' root=PARTLABEL=wrong'
    check_emmc(image, root, contract, blob, errors)
    assert errors
print('eMMC image and slot checks passed')
