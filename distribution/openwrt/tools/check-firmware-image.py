#!/usr/bin/env python3
"""Assembled firmware image admission (SC-OWRT, board container stage; ADR-0015 decision 5).

Checks the unsigned board artifacts and the root filesystem they carry against the board
image contract (devices/<id>/image.toml) and the admitted SC-KERNEL cohort. Offline only;
nothing here touches a device or makes a candidate deployable.

  boot     Android v2 header fields equal the contract; kernel and DT image are the cohort's
           bytes unchanged; the framing reproduces byte for byte; room is left for the
           certificate trailer inside the partition.
  emmc     partition fit, exact SquashFS prefix, fstools marker and LK handoff.
  ubi      every EC/VID header and the volume table carry valid CRCs; exactly the contract
           volumes (static rootfs, dynamic rootfs_data); the static volume's
           per-LEB data CRCs hold; within the bootstrap profile geometry and maximum root size.
  static   the static volume is the distribution SquashFS followed by the minimum zero
           padding to the contract's static_alignment, so it is a whole number of block
           sectors and the block device ubiblock exposes covers the SquashFS bytes_used; the
           SquashFS is completely readable from the block-visible bytes alone (unsquashfs
           listing and full extraction, when --unsquashfs is given); the cohort's storage
           contract (embedded bootstrap geometry, volumes, maximum root) is the board's.
  layout   the volume table fills the partition exactly: static rootfs, rootfs_data with every
           remaining PEB and no autoresize, the UBI internal volumes and the bad-PEB reserve
           that the cohort kernel's CONFIG_MTD_UBI_BEB_LIMIT requires over the NAND device.
  rootfs   native image-stage requirements of the cohort: per-unit runtime calibration and
           physical identity installed exactly as tested, OpenWrt caldata loader present,
           procd firmware hotplug reaches /etc/hotplug.d/firmware, fstools overlay mount,
           DT calibration requests served by the board profile, CCMNI not touched.

  check-firmware-image.py --contract devices/e5-250ma/image.toml --cohort DIR
      --cohort-manifest M.json --boot boot_a-unsigned.img --ubi rootfs_a.ubi
      --squashfs ROOT.squashfs --rootfs-tree DIR --product SRC --output report.json
      [--unsquashfs PATH]
"""
import argparse
import hashlib
import importlib.util
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import tomllib
import zlib
from pathlib import Path

UBI_EC_MAGIC, UBI_VID_MAGIC = 0x55424923, 0x55424921
LAYOUT_VOL = 0x7FFFEFFF
VTBL_REC = 172


def sha(b):
    return hashlib.sha256(b).hexdigest()


def ubi_crc(b):
    return zlib.crc32(b) ^ 0xFFFFFFFF   # UBI: crc32_le seeded with ~0, no final inversion


def check_ubi(img, peb, page, max_root, part_size, want_volumes, findings):
    rep = {'bytes': len(img), 'peb': peb}
    if len(img) % peb or not img:
        findings.append(f'ubi: size {len(img)} is not a whole number of {peb}-byte PEBs')
        return rep, None
    if len(img) > part_size:
        findings.append(f'ubi: image {len(img)} exceeds the partition {part_size}')
    lebs, seqs, layout = {}, set(), []
    vid_off = data_off = None
    for n in range(len(img) // peb):
        b = img[n * peb:(n + 1) * peb]
        ec = struct.unpack_from('>IB3xQIII32xI', b, 0)
        if ec[0] != UBI_EC_MAGIC or ec[6] != ubi_crc(b[:60]):
            findings.append(f'ubi: PEB {n} EC header invalid')
            continue
        vid_off, data_off = ec[3], ec[4]
        seqs.add(ec[5])
        v = b[vid_off:vid_off + 64]
        if v == b'\xff' * 64:
            continue
        (magic, _ver, vtype, _copy, _compat, vol, lnum, dsize, used, dpad, dcrc, _sq,
         hcrc) = struct.unpack_from('>IBBBBII4xIIII4xQ12xI', v, 0)
        if magic != UBI_VID_MAGIC or hcrc != ubi_crc(v[:60]):
            findings.append(f'ubi: PEB {n} VID header invalid')
            continue
        data = b[data_off:]
        if vol == LAYOUT_VOL:
            layout.append(data)
        else:
            if (vol, lnum) in lebs:
                findings.append(f'ubi: volume {vol} LEB {lnum} mapped twice')
            lebs[(vol, lnum)] = (vtype, dsize, used, dcrc, data)
    if len(seqs) != 1:
        findings.append(f'ubi: inconsistent image sequence numbers {sorted(seqs)}')
    if vid_off != page or data_off != 2 * page:
        findings.append(f'ubi: header offsets {vid_off}/{data_off} do not match page {page}')
    leb = peb - (data_off or 0)
    rep.update({'leb': leb, 'pebs': len(img) // peb, 'image_seq': sorted(seqs)})
    if len(layout) != 2 or layout[0] != layout[1]:
        findings.append('ubi: layout volume must have two identical copies')
        return rep, None
    vols = {}
    for i in range(128):
        r = layout[0][i * VTBL_REC:(i + 1) * VTBL_REC]
        resv, _align, _pad, vtype, upd, nlen = struct.unpack_from('>IIIBBH', r, 0)
        if not resv and not nlen:
            continue
        name, flags = r[16:16 + nlen].decode(), r[144]
        if struct.unpack_from('>I', r, 168)[0] != ubi_crc(r[:168]):
            findings.append(f'ubi: volume table record {i} CRC invalid')
        vols[i] = {'name': name, 'type': {1: 'dynamic', 2: 'static'}.get(vtype, vtype),
                   'reserved_pebs': resv, 'autoresize': bool(flags & 1), 'update_marker': upd}
    rep['volumes'] = vols
    want = {v['id']: v for v in want_volumes}
    if sorted(vols) != sorted(want):
        findings.append(f'ubi: volumes {sorted(vols)} differ from the contract {sorted(want)}')
    for i, w in want.items():
        g = vols.get(i)
        if not g:
            continue
        if g['name'] != w['name'] or g['type'] != w['type'] or g['autoresize'] != bool(w.get('autoresize')):
            findings.append(f'ubi: volume {i} is {g}, contract {w}')
        if g['update_marker']:
            findings.append(f'ubi: volume {i} carries an update marker')
    static = None
    for i, g in vols.items():
        if g['type'] != 'static':
            continue
        mine = sorted((l, x) for (v, l), x in lebs.items() if v == i)
        used = {x[2] for _, x in mine}
        if [l for l, _ in mine] != list(range(len(mine))) or used != {len(mine)} or g['reserved_pebs'] != len(mine):
            findings.append(f'ubi: static volume {i} LEBs {[l for l, _ in mine]} incomplete or used_ebs {used}')
            continue
        out = b''
        for l, (vtype, dsize, _, dcrc, data) in mine:
            if vtype != 2 or ubi_crc(data[:dsize]) != dcrc:
                findings.append(f'ubi: static volume {i} LEB {l} data CRC invalid')
            out += data[:dsize]
        static = out
        rep['static_bytes'] = len(out)
        rep['static_sha256'] = sha(out)
        if len(out) > max_root:
            findings.append(f'ubi: static root {len(out)} exceeds the maximum {max_root}')
    for (v, l), x in lebs.items():
        if v not in vols:
            findings.append(f'ubi: LEB {l} of undeclared volume {v}')
    return rep, static


def squashfs_tree(unsquashfs, image, out):
    """Listing and per-file digests of a SquashFS image, every data block read (unsquashfs)."""
    listing = subprocess.run([unsquashfs, '-lln', str(image)], capture_output=True, text=True)
    if listing.returncode:
        return None, listing.stderr.strip()[-300:]
    d = Path(out)
    x = subprocess.run([unsquashfs, '-q', '-n', '-no-xattrs', '-f', '-d', str(d), str(image)],
                       capture_output=True, text=True)
    # Device nodes cannot be created unprivileged; every other entry must extract.
    errs = [l for l in (x.stderr + x.stdout).splitlines()
            if l.strip() and 'create_inode: could not create character device' not in l
            and 'create_inode: could not create block device' not in l and 'mknod' not in l]
    if x.returncode and errs:
        return None, ' '.join(errs)[-300:]
    files = {}
    for f in sorted(d.rglob('*')):
        if f.is_file() and not f.is_symlink():
            files[str(f.relative_to(d))] = sha(f.read_bytes())
    lines = [l.split(None, 5)[-1] if len(l.split(None, 5)) == 6 else l for l in listing.stdout.splitlines()]
    return {'entries': lines, 'files': files}, None


def check_static_root(static, root_img, r, storage, unsquashfs, findings):
    align, sector, max_root = r['static_alignment'], r['block_sector'], r['max_root_bytes']
    rep = {'static_alignment': align, 'block_sector': sector}
    if len(root_img) < 96 or root_img[:4] != b'hsqs':
        findings.append('static: distribution root is not a SquashFS 4 image')
        return rep
    used = struct.unpack_from('<Q', root_img, 40)[0]
    n = len(static)
    visible = n // sector * sector
    rep.update({'squashfs_bytes_used': used, 'static_bytes': n, 'block_visible_bytes': visible,
                'padding_bytes': n - len(root_img)})
    if used != len(root_img):
        findings.append(f'static: SquashFS bytes_used {used} differs from the artifact size {len(root_img)}')
    if align % sector or n % sector:
        findings.append(f'static: volume of {n} bytes is not a whole number of {sector}-byte sectors; '
                        f'ubiblock hides the last {n % sector}')
    if n % align:
        findings.append(f'static: volume of {n} bytes is not aligned to {align}')
    if visible < used:
        findings.append(f'static: block-visible capacity {visible} is below the SquashFS size {used}')
    if static[:len(root_img)] != root_img:
        findings.append('static: rootfs volume does not begin with the distribution SquashFS')
    else:
        pad = static[len(root_img):]
        if pad.strip(b'\0'):
            findings.append('static: volume padding is not zero')
        if len(pad) >= align:
            findings.append(f'static: padding of {len(pad)} bytes exceeds the minimum to {align}')
    if n > max_root:
        findings.append(f'static: volume {n} exceeds the maximum root {max_root}')
    # Bootstrap compatibility: the frozen cohort's storage contract (the embedded bootstrap's
    # geometry, volume types and maximum root; lock-pinned manifest) is the board contract.
    want = {'mtd-name': r['mtd_name'], 'mtd-index': r['mtd_index'], 'offset': r['offset'], 'size': r['size'],
            'erase-block': r['erase_block'], 'page': r['page'], 'max-root-bytes': max_root,
            'volumes': [{k: v for k, v in x.items() if k in ('id', 'name', 'type')} for x in r['volumes']]}
    if not storage:
        findings.append('static: cohort manifest declares no storage contract')
    else:
        got = dict(storage, volumes=[{k: v for k, v in x.items() if k in ('id', 'name', 'type')}
                                     for x in storage.get('volumes', [])])
        bad = {k: (got.get(k), v) for k, v in want.items() if got.get(k) != v}
        # Volume flags beyond what the bootstrap enforces (id, name, type) are board policy.
        rep['cohort_volume_flags'] = [{k: v for k, v in x.items() if k not in ('id', 'name', 'type')}
                                      for x in storage.get('volumes', [])]
        rep['bootstrap_storage_agrees'] = not bad
        if bad:
            findings.append(f'static: cohort storage contract differs from the board contract {bad}')
    if unsquashfs:
        with tempfile.TemporaryDirectory() as t:
            vis, art = Path(t) / 'visible.squashfs', Path(t) / 'artifact.squashfs'
            vis.write_bytes(static[:visible])
            art.write_bytes(root_img)
            a, ea = squashfs_tree(unsquashfs, vis, Path(t) / 'v')
            b, eb = squashfs_tree(unsquashfs, art, Path(t) / 'a')
            rep['block_visible_readable'] = a is not None
            if a is None:
                findings.append(f'static: SquashFS not readable from the block-visible bytes: {ea}')
            elif b is None:
                findings.append(f'static: distribution SquashFS not readable: {eb}')
            elif a != b:
                findings.append('static: block-visible SquashFS content differs from the distribution SquashFS')
            else:
                rep['block_visible_entries'] = len(a['entries'])
                rep['block_visible_files_read'] = len(a['files'])
    return rep


def ubi_beb_reserve(limit, device_bytes, peb):
    """UBI's bad-PEB reserve (drivers/mtd/ubi/build.c get_bad_peb_limit): limit per 1024 PEBs of
    the whole NAND device, rounded up."""
    pebs = device_bytes // peb
    r = pebs * limit // 1024
    if r * 1024 // limit < pebs:
        r += 1
    return r


def check_layout(vols, r, kconfig, findings):
    """The image fixes the partition's PEB budget: static rootfs, rootfs_data taking every
    remaining PEB, the UBI internal volumes and the cohort kernel's bad-PEB reserve."""
    part = r['size'] // r['erase_block']
    reserve, internal = r['ubi_bad_peb_reserve'], r['ubi_internal_pebs']
    rep = {'partition_pebs': part, 'internal_pebs': internal, 'bad_peb_reserve': reserve}
    limit = re.search(r'^CONFIG_MTD_UBI_BEB_LIMIT=(\d+)$', kconfig or '', re.M)
    if not limit:
        findings.append('layout: cohort kernel.config declares no CONFIG_MTD_UBI_BEB_LIMIT')
    else:
        want = ubi_beb_reserve(int(limit.group(1)), r['nand_device_bytes'], r['erase_block'])
        rep['kernel_beb_limit'], rep['kernel_bad_peb_reserve'] = int(limit.group(1)), want
        if want != reserve:
            findings.append(f'layout: contract bad-PEB reserve {reserve} differs from the cohort kernel\'s {want}')
    if re.search(r'^CONFIG_MTD_UBI_FASTMAP=y$', kconfig or '', re.M):
        findings.append('layout: cohort kernel enables UBI fastmap; the internal PEB budget does not account for it')
    names = {v['name']: v for v in vols.values()}
    root, data = names.get('rootfs'), names.get('rootfs_data')
    if not root or not data:
        return rep
    used = sum(v['reserved_pebs'] for v in vols.values())
    rep.update({'rootfs_pebs': root['reserved_pebs'], 'rootfs_data_pebs': data['reserved_pebs'],
                'unallocated_pebs': part - internal - reserve - used})
    if any(v['autoresize'] for v in vols.values()):
        findings.append('layout: a volume carries autoresize; the first read-write attach would resize it '
                        'with that kernel\'s own bad-PEB reserve')
    want_data = part - internal - reserve - root['reserved_pebs']
    if data['reserved_pebs'] != want_data:
        findings.append(f'layout: rootfs_data reserves {data["reserved_pebs"]} PEBs, not the {want_data} left after '
                        f'rootfs {root["reserved_pebs"]}, {internal} internal and a {reserve} bad-PEB reserve')
    if used + internal + reserve != part:
        findings.append(f'layout: volumes {used} + internal {internal} + reserve {reserve} do not fill the {part}-PEB partition')
    return rep


def check_boot(img, c, cohort, dtimg, findings):
    s = importlib.util.spec_from_file_location('b', Path(__file__).resolve().parents[1] / 'targets/common/android_bootimg_v2.py')
    b = importlib.util.module_from_spec(s)
    s.loader.exec_module(b)
    h = c['boot']['header']
    ok, p, _ = b.reproduce(img, h['offsets']['kernel'])
    got = {'board': p['board'], 'cmdline': p['cmdline'], 'os_version': p['os_version'],
           'page': p['page'], 'base': p['base'], 'offsets': p['offsets']}
    want = {'board': h['board'], 'cmdline': h['cmdline'], 'os_version': h['os_version'],
            'page': h['page'], 'base': h['base'], 'offsets': h['offsets']}
    if got != want:
        findings.append(f'boot: header {got} differs from the contract {want}')
    if not ok or p['unsigned_len'] != len(img):
        findings.append('boot: framing does not reproduce the image exactly')
    if p['ramdisk'] or p['second']:
        findings.append('boot: unexpected ramdisk or second stage (the bootstrap is embedded in the kernel)')
    kern, dt = (cohort / 'Image.gz').read_bytes(), (cohort / dtimg).read_bytes()
    if p['kernel'] != kern:
        findings.append('boot: kernel differs from the cohort Image.gz')
    if p['dtb'] != dt:
        findings.append(f'boot: DT image differs from the cohort {dtimg}')
    limit = c['boot']['partition_bytes'] - c['boot']['certificate_reserve']
    if len(img) > limit:
        findings.append(f'boot: {len(img)} bytes leaves no certificate reserve in partition (limit {limit})')
    return {'bytes': len(img), 'sha256': sha(img), 'header_page_sha256': sha(img[:p['page']]),
            'body_sha256': sha(img[p['page']:]), 'kernel_sha256': sha(kern), 'dtimg': dtimg,
            'dtimg_sha256': sha(dt), 'headroom_bytes': c['boot']['partition_bytes'] - len(img)}, dt


def conf_value(text, key):
    m = re.search(rf'^{key}="?([^"\n]*)"?$', text, re.M)
    return m.group(1) if m else None


def check_emmc(img, squash, c, dt, findings):
    r = c['root']
    align = r['overlay_alignment']
    offset = (len(squash) + align - 1) // align * align
    if len(squash) < 96 or squash[:4] != b'hsqs' or not img.startswith(squash):
        findings.append('emmc: expected exact distribution SquashFS')
    else:
        used = int.from_bytes(squash[40:48], 'little')
        if not 96 <= used <= len(squash) or (used + align - 1) // align * align != offset:
            findings.append('emmc: inconsistent SquashFS overlay offset')
    if img[offset:] != bytes.fromhex('deadc0de') or img[len(squash):offset].strip(b'\xff\x00'):
        findings.append('emmc: invalid rootdisk padding or marker')
    free = r['partition_bytes'] - offset
    if len(img) > r['partition_bytes'] or free < r.get('minimum_fresh_overlay_bytes', 0):
        findings.append('emmc: insufficient partition or overlay space')
    args = c['boot']['header']['cmdline'].split()
    roots = [a for a in args if a.startswith('root=')]
    if 'lk_root_seed' in r:
        if roots or ('root=' + r['lk_root_seed'] + ' ').encode() not in dt.replace(b'\0', b' '):
            findings.append('emmc: missing or overridden LK root seed')
    elif roots != ['root=PARTLABEL=' + r['partition']]:
        findings.append('emmc: incorrect root partition label')
    return {'sha256': sha(img), 'overlay_offset': offset, 'overlay_bytes': free}


def check_rootfs(tree, product, dt, findings, c):
    rep = {}
    for f in ('sbin/mount_root', 'lib/preinit/80_mount_root'):
        if not (tree / f).exists():
            findings.append(f'rootfs: fstools overlay component /{f} missing')
    if c['root'].get('medium') == 'emmc-gpt' and not any(
            (tree / d / 'mkfs.ext4').is_file() for d in ('sbin', 'usr/sbin')):
        findings.append('rootfs: missing ext4 formatter')
    if c['root'].get('identity') == 'none':
        return rep
    pkg = product / 'distribution/openwrt/feed/system/unit-identity/files'
    tested = {str(f.relative_to(pkg)): f for f in pkg.rglob('*') if f.is_file()}
    board = product / 'devices' / c['device'] / 'base-files'
    tested.update({str(f.relative_to(board)): f for f in (board / 'lib/board-identity').glob('*.conf')})
    for rel, src in sorted(tested.items()):
        inst = tree / rel
        if not inst.is_file() or inst.read_bytes() != src.read_bytes():
            findings.append(f'rootfs: /{rel} missing or differs from the tested source')
    rep['identity_calibration_files'] = {('/' + r): sha(s.read_bytes()) for r, s in sorted(tested.items())}
    # The kernel tries /lib/firmware before the user-mode helper: a shipped calibration file
    # would bypass per-unit validation (and carry another unit's identity).
    for d in ('lib/firmware', 'usr/lib/firmware'):
        shipped = [str(f.relative_to(tree)) for f in (tree / d / 'mediatek/calibration').rglob('*')] \
            if (tree / d / 'mediatek/calibration').exists() else []
        if shipped:
            findings.append(f'rootfs: calibration shipped in the image ({shipped}) bypasses runtime validation')
    hp = tree / 'etc/hotplug.json'
    hj = hp.read_text() if hp.is_file() else ''
    if 'FIRMWARE' not in hj or 'hotplug-call' not in hj:
        findings.append('rootfs: procd hotplug rules do not pass firmware requests to hotplug-call')
    confs = list((tree / 'lib/board-identity').glob('*.conf'))
    if len(confs) != 1:
        findings.append(f'rootfs: expected one board identity profile, found {len(confs)}')
        return rep
    text = confs[0].read_text()
    if c['root'].get('identity') == 'rtl8189es':
        name = (conf_value(text, 'RTL8189ES_CALIBRATION') or '').split('|')[0]
        if not name or any((tree / d / name).exists() for d in ('lib/firmware', 'usr/lib/firmware')):
            findings.append('rootfs: missing runtime RTL calibration profile or shipped calibration')
        return rep
    cal = tree / 'lib/functions/caldata.sh'
    if not cal.is_file() or 'caldata_sysfsload_from_file()' not in cal.read_text():
        findings.append('rootfs: OpenWrt caldata loader /lib/functions/caldata.sh missing')
    served = sorted(e.split('|')[0] for e in (conf_value(text, 'CALIBRATION') or '').split())
    requested = sorted(set(m.decode() for m in re.findall(rb'mediatek/calibration/[A-Za-z0-9_.-]+\.bin', dt)))
    rep['calibration'] = {'requested_by_dt': requested, 'served_by_profile': served}
    if not requested or requested != served:
        findings.append(f'rootfs: DT requests calibration {requested}, profile serves {served}')
    ports = [p.split('|')[0] for p in (conf_value(text, 'ETHERNET_PORTS') or '').split()]
    rep['identity_ports'] = ports
    if any(p.startswith('ccmni') for p in ports) or 'ccmni' in (tree / 'etc/board.d/04_unit_identity').read_text():
        findings.append('rootfs: unit identity touches CCMNI interfaces')
    script = (tree / 'etc/board.d/04_unit_identity').read_text()
    if re.search(r'\buci\s+(set|commit|delete|add)', script):
        findings.append('rootfs: unit identity writes UCI directly (board.json defaults only)')
    return rep


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for n in ('contract', 'cohort', 'cohort-manifest', 'boot', 'squashfs', 'rootfs-tree', 'product', 'output'):
        a.add_argument('--' + n, type=Path, required=True)
    root = a.add_mutually_exclusive_group(required=True)
    root.add_argument('--ubi', type=Path)
    root.add_argument('--emmc', type=Path)
    a.add_argument('--unsquashfs', help='unsquashfs binary: read the SquashFS from the block-visible bytes')
    x = a.parse_args()
    c = tomllib.loads(x.contract.read_text())
    m = json.loads(x.cohort_manifest.read_text())
    dtimgs = [d for d in m['device-tree']['artifacts'] if d.endswith('.dtimg')]
    findings = []
    if len(dtimgs) != 1:
        findings.append(f'cohort declares {len(dtimgs)} DT images')
    boot, dt = check_boot(x.boot.read_bytes(), c, x.cohort, dtimgs[0], findings)
    r = c['root']
    root_img = x.squashfs.read_bytes()
    medium = r.get('medium', 'nand-ubi' if 'mtd_name' in r else None)
    if medium == 'nand-ubi' and x.ubi:
        ubi, static = check_ubi(x.ubi.read_bytes(), r['erase_block'], r['page'], r['max_root_bytes'],
                                r['size'], r['volumes'], findings)
        if static is not None:
            ubi['static'] = check_static_root(static, root_img, r, m.get('storage'), x.unsquashfs, findings)
        if ubi.get('volumes'):
            kc = x.cohort / 'kernel.config'
            ubi['layout'] = check_layout(ubi['volumes'], r, kc.read_text() if kc.is_file() else None, findings)
        ubi['sha256'] = sha(x.ubi.read_bytes())
        container = {'ubi': ubi}
    elif medium == 'emmc-gpt' and x.emmc:
        container = {'emmc': check_emmc(x.emmc.read_bytes(), root_img, c, dt, findings)}
    else:
        a.error('wrong root format for image contract')
    rootfs = check_rootfs(x.rootfs_tree, x.product, dt, findings, c)
    report = {'schema': 1, 'device': c['device'], 'cohort': m['cohort-id'],
              'squashfs_sha256': sha(root_img), 'boot': boot, **container, 'rootfs': rootfs,
              'findings': findings,
              'scope': 'offline assembled-image admission; unsigned; no hardware qualification; deployment not authorised'}
    x.output.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    print(f'firmware image admission: {len(findings)} findings')
    for f in findings:
        print('  ' + f)
    sys.exit(1 if findings else 0)


if __name__ == '__main__':
    main()
