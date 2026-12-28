#!/usr/bin/env python3
"""E5-250MA sysupgrade hook: image refusals, write/verify/retry and the failed-write rescue,
against fixture paths and stubbed flash tools. PATH holds only what stage2 puts in the RAM
system, so a command missing there fails here too. No device, no NAND."""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
E5 = ROOT / 'devices/e5-250ma'
HOOK = E5 / 'base-files/lib/upgrade/rootfs_a.sh'
# OpenWrt 25.12 stage2 list (the part a host has) plus this board's sha256sum
RAM_TOOLS = ('cat dd tar gzip ls basename find cp mv rm mkdir rmdir touch chmod sleep printf wc grep awk '
             'sed cut sort tail date sync sha256sum').split()
n = 0


def ok(cond, name, detail=''):
    global n
    if not cond:
        sys.exit(f'FAIL {name}: {detail}')
    n += 1


def sha(b):
    return hashlib.sha256(b).hexdigest()


def pack(d, notes):
    c = d / 'candidate'
    (c / 'tree/lib/kernel-identity').mkdir(parents=True)
    squashfs, ubi = b'hsqs' + b'r' * 5000, b'UBI#' + b'u' * (262144 - 4)
    (c / 'root.squashfs').write_bytes(squashfs)
    (c / 'rootfs_a.ubi').write_bytes(ubi)
    (c / 'tree/lib/kernel-identity/notes.sha256').write_text(sha(notes) + '\n')
    (c / 'admission.json').write_text(json.dumps({
        'device': 'e5-250ma', 'findings': [], 'squashfs_sha256': sha(squashfs), 'ubi': {'sha256': sha(ubi)}}))
    packer = [sys.executable, '-I', str(E5 / 'install/pack-sysupgrade.py'), str(c), str(d / 'img')]
    subprocess.run(packer, check=True, capture_output=True)
    (d / 'root').write_bytes(squashfs + b'\0' * (-len(squashfs) % 4096))
    (c / 'rootfs_a.ubi').write_bytes(ubi + b'x')
    ok(subprocess.run(packer, capture_output=True).returncode != 0, 'packer refuses an unadmitted root')


STUBS = '''
v() { echo "$*"; }
find_mtd_index() { [ "$1" = boot_a ] && echo 27 || echo 29; }
mtd() { # in a pipeline, so failures are counted in a file
	echo "BOOT $*"; echo x >> $D/boots
	if [ $(wc -l < $D/boots) -gt $BOOTFAILS ]; then cat > $D/dev/mtd27; else cat > /dev/null; fi
}
nand_detach_ubi() { echo DETACH; [ ! -e $D/busy ] && rm -rf $D/sys/class/ubi; }
nand_find_ubi() { [ -d $D/sys/class/ubi/ubi0 ] && echo ubi0; }
nand_find_volume() { # an existing node is kept, as in nand.sh
	[ -e $D/dev/ubi0_0 ] || cp $D/root $D/dev/ubi0_0
	[ ! -e $D/bad ] || mv $D/bad $D/dev/ubi0_0
	echo ubi0_0
}
nand_restore_config() { echo RESTORE; rm "$1"; [ -z "$RESTORE_FAIL" ]; }
ubiformat() { echo "FORMAT $1"; [ "$FAILS" = 0 ] || { FAILS=$((FAILS-1)); return 1; }; }
ubiattach() {
	mkdir -p $D/sys/class/ubi/ubi0 $D/sys/class/ubi/ubi0_0 $D/sys/class/ubi/ubi0_1
	echo static > $D/sys/class/ubi/ubi0_0/type; echo 8192 > $D/sys/class/ubi/ubi0_0/data_bytes
	echo dynamic > $D/sys/class/ubi/ubi0_1/type; echo rootfs_data > $D/sys/class/ubi/ubi0_1/name
}
reboot() { echo REBOOT; exit 0; }
sync() { :; }
nft() { :; }
ifconfig() { echo "IF $*"; }
dropbear() { echo "SSH $*"; exit 0; }
'''


def run(d, call, **env):
    hook = HOOK.read_text()
    for p in ('/proc/', '/sys/', '/dev/ubi', '/dev/$vol', '/dev/mtd$(find', '/tmp/', '/var/run/cellular', '/etc/diag'):
        hook = hook.replace(p, str(d) + p)
    hook = hook.replace('mkdir -p /root /var/run', ':')
    (d / 'boots').unlink(missing_ok=True)
    (d / 'hook.sh').write_text(STUBS + hook + f'\n{call}\n')
    (d / 'dev/ubi0_0').write_text('old root')    # a stale node, as on the tmpfs /dev
    (d / 'sys/class/ubi/ubi0').mkdir(parents=True, exist_ok=True)
    p = subprocess.run(['/bin/sh', str(d / 'hook.sh')], capture_output=True, text=True, timeout=60,
                       env={'PATH': str(d / 'bin'), 'D': str(d), 'FAILS': '0', 'BOOTFAILS': '0', **env})
    ok('not found' not in p.stderr, f'{call}: only RAM-system commands', p.stderr)
    return p.returncode, p.stdout


with tempfile.TemporaryDirectory() as t:
    d = Path(t).resolve()
    for x in ('bin', 'dev', 'tmp', 'proc', 'sys/kernel', 'sys/class/mtd/mtd29'):
        (d / x).mkdir(parents=True)
    for tool in RAM_TOOLS:
        os.symlink(shutil.which(tool) or sys.exit(f'host lacks {tool}'), d / 'bin' / tool)
    notes = b'running kernel notes'
    (d / 'sys/kernel/notes').write_bytes(notes)
    (d / 'proc/cmdline').write_text('root=/dev/ubiblock0_0 bootslot=a quiet\n')
    mtd = {'offset': 325058560, 'size': 67108864, 'erasesize': 262144, 'writesize': 4096, 'bad_blocks': 0}
    for k, val in mtd.items():
        (d / 'sys/class/mtd/mtd29' / k).write_text(f'{val}\n')
    pack(d, notes)
    check = f'platform_check_image {d}/img'
    ok(run(d, check)[0] == 0, 'a good image is accepted')

    for path, bad, name in (
            ('sys/kernel/notes', b'another kernel', 'other kernel'),
            ('proc/cmdline', b'bootslot=b\n', 'slot B'),
            ('sys/class/mtd/mtd29/bad_blocks', b'1\n', 'bad block'),
            ('sys/class/mtd/mtd29/offset', b'0\n', 'other partition'),
            ('img', (d / 'img').read_bytes()[:100000], 'truncated'),
            ('img', (d / 'img').read_bytes().replace(b'u' * 9, b'u' * 8 + b'x', 1), 'damaged'),
            ('img', b'junk', 'not an image')):
        good = (d / path).read_bytes()
        (d / path).write_bytes(bad)
        code, out = run(d, check)
        ok(code == 74 and 'refused' in out, f'{name} refused, not forceable', (code, out))
        out = run(d, f'platform_do_upgrade {d}/img')[1]
        ok('FORMAT' not in out and 'REBOOT' in out, f'{name}: nothing written', out)
        (d / path).write_bytes(good)

    upgrade = f'platform_do_upgrade {d}/img; echo DONE'
    archive = d / 'tmp/sysupgrade.tgz'
    out = run(d, upgrade, UPGRADE_BACKUP='1')[1]
    ok('FORMAT' not in out and 'REBOOT' in out, 'missing requested settings stop before write', out)
    out = run(d, upgrade)[1]
    ok(out.endswith('DONE\n') and 'RESTORE' not in out, 'clean installation', out)
    archive.write_bytes(b'kept')
    out = run(d, upgrade, UPGRADE_BACKUP='1', RESTORE_FAIL='1')[1]
    ok(out.count('FORMAT') == 1 and 'settings restore failed' in out and 'SSH ' in out
       and 'REBOOT' not in out and 'DONE' not in out and archive.read_bytes() == b'kept',
       'failed restore keeps RAM rescue and original settings', out)
    out = run(d, upgrade, UPGRADE_BACKUP='1')[1]
    ok(not archive.exists() and out.count('FORMAT') == 1 and out.endswith('RESTORE\nDONE\n'), 'written, verified, settings kept', out)
    archive.write_bytes(b'kept')
    out = run(d, upgrade, FAILS='1')[1]
    ok(out.count('FORMAT') == 2 and out.endswith('RESTORE\nDONE\n'), 'failed write retried', out)
    archive.write_bytes(b'kept')
    (d / 'bad').write_bytes(b'w' * 8192)
    out = run(d, upgrade)[1]
    ok(out.count('FORMAT') == 2 and out.endswith('RESTORE\nDONE\n'), 'failed read-back retried', out)
    (d / 'busy').touch()
    out = run(d, upgrade)[1]
    ok('FORMAT' not in out and 'REBOOT' in out, 'a busy root is never written', out)
    (d / 'busy').unlink()
    (d / 'tmp/e5-lan').write_text('192.168.7.1\n')
    out = run(d, upgrade, FAILS='9')[1]
    ok(out.count('FORMAT') == 3 and 'REBOOT' not in out and 'DONE' not in out and 'RESTORE' not in out
       and 'SSH -s -p 192.168.7.1:22' in out, 'unwritten root: no reboot, key-only SSH on the LAN', out)

    # A new kernel: same root checks, then boot_a, only where the running kernel allows it.
    (d / 'tmp/e5-lan').write_text('192.168.1.1\n')
    img = (d / 'img').read_bytes()
    arm = d / 'sys/kernel/debug/e5_boot_a_arm'
    mtd27 = {'offset': 290455552, 'size': 33554432, 'erasesize': 262144, 'writesize': 4096, 'bad_blocks': 0}
    (d / 'sys/class/mtd/mtd27').mkdir()
    for k, val in mtd27.items():
        (d / 'sys/class/mtd/mtd27' / k).write_text(f'{val}\n')
    old, new = b'old kernel'.ljust(33554432, b'\xff'), b'new kernel'.ljust(33554432, b'\xff')
    (d / 'dev/mtd27').write_bytes(old)

    def with_boot(boot, notes, claimed=None):
        out = io.BytesIO()
        with tarfile.open(fileobj=io.BytesIO(img)) as a, tarfile.open(fileobj=out, mode='w', format=tarfile.USTAR_FORMAT) as b:
            for m in a:
                data = a.extractfile(m).read()
                if m.name.endswith('CONTROL'):
                    data = re.sub(rb'kernel_notes_sha256=.*', b'kernel_notes_sha256=' + sha(notes).encode(), data)
                    data += f'boot_sha256={sha(claimed or boot)}\n'.encode()
                m.size = len(data)
                b.addfile(m, io.BytesIO(data))
            i = tarfile.TarInfo('sysupgrade-e5-250ma/boot_a.img')
            i.size = len(boot)
            b.addfile(i, io.BytesIO(boot))
        (d / 'img').write_bytes(out.getvalue())

    with_boot(new, b'new notes')
    code, out = run(d, check)
    ok(code == 74 and 'cannot install' in out, 'new kernel refused where boot_a cannot be opened', out)
    with_boot(new, notes)
    out = run(d, upgrade)[1]
    ok('FORMAT' in out and 'BOOT' not in out.replace('REBOOT', ''), 'old kernel: matching root only', out)
    arm.parent.mkdir()
    arm.touch()
    archive.write_bytes(b'kept')
    with_boot(new, b'new notes')
    out = run(d, upgrade)[1]
    ok(out.count('BOOT -q write - boot_a') == 1
       and out.index('FORMAT') < out.index('BOOT') and out.endswith('RESTORE\nDONE\n')
       and (d / 'dev/mtd27').read_bytes() == new and arm.read_text() == 'RUN-E5-BOOT-A\n', 'root then kernel written', out)
    with_boot(new, notes)
    ok('BOOT' not in run(d, upgrade)[1], 'the installed kernel is not rewritten')
    (d / 'dev/mtd27').write_bytes(old)
    out = run(d, upgrade, BOOTFAILS='2')[1]
    ok(out.count('BOOT -q') == 3 and out.endswith('DONE\n'), 'failed kernel write retried', out)
    (d / 'dev/mtd27').write_bytes(old)
    out = run(d, upgrade, BOOTFAILS='9')[1]
    ok(out.count('BOOT -q') == 3 and 'REBOOT' not in out and 'DONE' not in out and 'SSH' in out,
       'unwritten kernel: no reboot, SSH on the LAN', out)
    for path, bad, name in (('bad_blocks', b'1\n', 'bad block'), ('offset', b'0\n', 'other partition')):
        (d / 'sys/class/mtd/mtd27' / path).write_bytes(bad)
        ok(run(d, check)[0] == 74, f'boot_a {name} refused')
        (d / 'sys/class/mtd/mtd27' / path).write_text(f'{mtd27[path]}\n')
    for boot, claimed, name in ((new[:-1], None, 'short'), (new, b'other', 'damaged')):
        with_boot(boot, b'new notes', claimed)
        out = run(d, upgrade)[1]
        ok('FORMAT' not in out and 'BOOT -q' not in out and 'REBOOT' in out, f'{name} kernel: nothing written', out)
    (d / 'img').write_bytes(img)

    # The cellular session is closed while the services still run.
    (d / 'etc').mkdir()
    (d / 'etc/diag.sh').write_text('set_state() { echo "LED $1"; }\n')
    close = 'sleep() { echo WAIT; }; ifdown() { echo "DOWN $1"; }; indicate_upgrade'
    ok(run(d, close)[1] == 'LED upgrade\n', 'no cellular session: nothing to close')
    (d / 'var/run/cellular').mkdir(parents=True)
    (d / 'var/run/cellular/wan').write_text('1')
    out = run(d, close)[1]
    ok('DOWN wan' in out and out.count('WAIT') == 20 and 'did not close' in out,
       'cellular asked to close; a stuck session cannot block the upgrade', out)

    family = (ROOT /'distribution/openwrt/targets/mt6890/base-files/lib/upgrade/platform.sh').read_text()
    ok(HOOK.name > 'platform.sh' and 'return 1' in family, 'other MT6890 boards still refuse')
print(f'E5 sysupgrade: {n} checks PASS')
