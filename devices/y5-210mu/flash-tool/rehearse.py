"""ARM64 Linux, isolated temporary VM directory. No block devices or real reboots."""
import gzip
import hashlib
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess


def digest(data):
    return hashlib.sha256(data).hexdigest()


def call(*args, **kw):
    return subprocess.run(args, check=True, **kw)


def put(path, data):
    p = root / path
    p.parent.mkdir(exist_ok=True, parents=True)
    assert not p.is_symlink()
    p.write_bytes(data if isinstance(data, bytes) else data.encode())


def shell(body, good=True, expect=''):
    result = subprocess.run(['chroot', root, '/bin/sh', '-s'], input=body,
                            text=True, capture_output=True, timeout=45,
                            env={'PATH': '/usr/sbin:/usr/bin:/sbin:/bin'})
    if (result.returncode == 0) != good or expect not in result.stdout + result.stderr:
        raise AssertionError((result.returncode, result.stdout, result.stderr))
    return result.stdout


def mounted(slot, n):
    put('proc/cmdline', f'ro bootslot={slot} root=/dev/mmcblk0p{n} rootwait\n')
    put('proc/self/mountinfo', f'26 1 179:{n} / /rom ro - squashfs /dev/root ro\n')


def slots_record(first, second):
    a, b = (first, second) if stock == 'a' else (second, first)
    return original[:2056] + bytes(a+b) + original[2064:]


def scenario(stock):
    global root
    other, live, inactive, boot = ('b', 28, 41, 39) if stock == 'a' else ('a', 41, 28, 26)
    root = Path('fixture-' + stock)
    call('unsquashfs', '-no-progress', '-processors', '2', '-d', root, 'sample.img', stdout=subprocess.DEVNULL)
    # No mounts. All device files are synthetic regular files. Replace any existing
    # /dev and the reboot applet before running the first shell in this tree.
    shutil.rmtree(root/'dev')
    put('dev/null', b'')
    (root/'sbin/reboot').unlink()
    put('sbin/reboot', '#!/bin/sh\necho restart > /tmp/reboot-requested\n')
    (root/'sbin/reboot').chmod(0o755)
    for path in ['tmp/stage', 'tmp/run/y5-modem', 'sys/block', 'overlay']:
        (root/path).mkdir(parents=True, exist_ok=True)
    put('etc/openwrt_release', "DISTRIB_RELEASE='23.05.3'\n")
    put('sys/kernel/notes', Path('kernel.notes').read_bytes())
    put('etc/shadow', shadow)
    mounted(stock, live)
    for n, label, size, start in [
        (1,'misc',1024,64),(26,'boot_a',65536,549952),(27,'rootfs_sig_a',1024,0),
        (28,'rootfs_a',131072,616512),(39,'boot_b',65536,948288),
        (40,'rootfs_sig_b',1024,0),(41,'rootfs_b',131072,1014848),
        (4,'nvcfg',65536,0),(5,'nvdata',65536,0),(6,'protect1',16384,0),
        (7,'protect2',16384,0),(8,'mcf1_a',16384,0),(9,'mcf2_a',16384,0),
        (10,'mcf1_b',16384,0),(11,'mcf2_b',16384,0),(47,'user_data',5883776,0)
    ]:
        p=f'sys/class/block/mmcblk0p{n}/'
        for key,value in [('uevent',f'PARTNAME={label}'),('size',size),('dev',f'179:{n}'),('ro',0),('start',start)]:
            put(p+key,str(value)+'\n')
        put(f'dev/mmcblk0p{n}', b'stock' if n in (26,28,39,41) else b'protected')
    for i in (0,1):
        put(f'dev/mmcblk0boot{i}',b'protected')
    for dst,src in [('app.ipk','payload/app.ipk'),('boot.gz','payload/boot.img.gz'),
                    ('root.gz','build/sample.gz'),('capability','firmware/capability')]:
        put('tmp/stage/'+dst,Path(src).read_bytes())
    start = [15,2,1,0]
    peer = [14,0,1,0]
    before=slots_record(start,peer)
    misc=root/'dev/mmcblk0p1'
    misc.write_bytes(before)
    keep={p:digest(p.read_bytes()) for p in (root/'dev').glob('mmc*') if p.name not in
          ('mmcblk0p1',f'mmcblk0p{inactive}',f'mmcblk0p{boot}')}
    def pins(name):
        return digest((root/'tmp/stage'/name).read_bytes())
    params=f"""set -eu
cd /tmp/stage
mode=install
expected_slot={stock}
expected_state={digest(before)}
app_hash={pins('app.ipk')}
app_manifest={constant('filesSHA')}
cap_hash={pins('capability')}
root_gz={pins('root.gz')}
boot_gz={pins('boot.gz')}
ow_boot={constant('bootSHA')}
ow_root={digest(sample)}
ow_size={offset}
ow_rom={digest(sample[:offset])}
"""
    # Only replace the known stock bytes and the block type test. Keep the
    # transfer checks and full firmware writes and reads unmodified.
    library=Path('firmware/slots.sh').read_text().replace('[ -b ', '[ -f ')
    script=Path('modem.sh').read_text()
    for key,data in [('bank',b'protected'),('sig',b'protected'),('stock_rom',b'stock'),('stock_boot',b'stock')]:
        script=re.sub('(?m)^'+key+'=.*',key+'='+digest(data),script)
    standins="""
uname() { case "$1" in -m) echo aarch64 ;; -r) cat /tmp/release ;; esac; }
pidof() { return 1; }
df() { echo "test 65536 15360 50176 23% $2"; }
opkg() {
    case "$1" in
        status) [ -f /tmp/installed ] && echo 'Status: install ok installed' ;;
        print-architecture) echo 'arch aarch64_cortex-a55_neon-vfpv4 10' ;;
        --noaction) return 0 ;;
        install) tar -xOzf "$2" data.tar.gz | tar -xzf - -C /; touch /tmp/installed ;;
        *) return 1 ;;
    esac
}
"""
    put('tmp/release','5.15.150')
    probe=params+'action=check\n'+standins+library+script
    apply=probe.replace('action=check','action=apply')
    shell(probe,expect='READY '+stock)
    mounted(other,live)
    shell(probe,False,'conflicting')
    mounted(stock,live)
    put('sys/block/loop1/loop/backing_file',f'/mmcblk0p{inactive}')
    shell(probe,False,'in use')
    put('sys/block/loop1/loop/backing_file',f'/mmcblk0p{live}')
    shell(apply.replace(pins('root.gz'),'0'*64),False,'SHA-256 mismatch')
    misc.write_bytes(slots_record([15,5,1,0],peer))
    shell(probe,False,'too high')
    misc.write_bytes(slots_record([15,1,1,0],peer))
    shell(apply,False,'Boot state changed')
    misc.write_bytes(before)
    shell(apply.replace('match "$node" "$3"', 'match "$node" bad'),False,'SHA-256 mismatch')
    assert misc.read_bytes()==slots_record(start,[14,6,0,0])
    assert (root/f'dev/mmcblk0p{boot}').read_bytes()==b'stock'
    misc.write_bytes(before)
    shell(apply,expect='SELECTED '+other)
    assert misc.read_bytes()==slots_record([14,2,1,0],[15,5,0,0])
    assert (root/f'dev/mmcblk0p{inactive}').read_bytes()==sample
    assert digest((root/f'dev/mmcblk0p{boot}').read_bytes())==constant('bootSHA')
    # The simulated stock package replaced some files. Restore the new provider's
    # worker for the first boot. The health check uses real jsonfilter and synthetic ubus replies.
    for p in ['usr/libexec/superconsole/radio-snapshot']:
        put(p,subprocess.check_output(['unsquashfs','-cat','sample.img',p]))
    put('usr/libexec/y5-install/slots.sh',library)
    put('tmp/release','6.18.44-sc-mt6890.1')
    put('proc/mounts','overlay / overlay rw 0 0\n/dev/loop0 /overlay ext4 rw 0 0\n')
    put('proc/uptime','60.0 10.0\n')
    put('proc/net/tcp','1: 00000000:0016 0 0A\n2: 00000000:0050 0 0A\n')
    put('proc/net/tcp6','')
    put('tmp/ubus',"""#!/bin/sh
case "$2" in
    system) echo '{"status":"running"}' ;;
    network.interface.lan) echo '{"up":true}' ;;
    service) echo '{"network":{"instances":{"one":{"running":true}},"dummy":0},"rpcd":{"instances":{"one":{"running":true}}},"dropbear":{"instances":{"one":{"running":true}}},"uhttpd":{"instances":{"one":{"running":true}}},"dnsmasq":{"instances":{"one":{"running":true}}}}' ;;
esac
""")
    (root/'tmp/ubus').chmod(0o755)
    mounted(other,inactive)
    put("sys/block/loop1/loop/backing_file", f"/mmcblk0p{inactive}")
    trial=slots_record([14,2,1,0],[15,6,0,0])
    guard='set -e\nsh /etc/uci-defaults/40-y5-radio\nBOOT_SUCCESS_WAIT=0 BOOT_SUCCESS_UBUS=/tmp/ubus sh /usr/libexec/y5-install/start\n'
    misc.write_bytes(trial)
    shell(guard)
    assert (root/'tmp/reboot-requested').exists()
    assert misc.read_bytes()==slots_record(start,[14,6,0,0])
    (root/'tmp/reboot-requested').unlink()
    put('tmp/run/y5-modem/ready','1')
    misc.write_bytes(trial)
    shell(guard,expect='milestones met')
    confirmed=slots_record([14,2,1,0],[15,0,1,0])
    assert misc.read_bytes()==confirmed and not (root/'tmp/reboot-requested').exists()
    misc.write_bytes(slots_record([14,2,1,0],[15,1,1,0]))
    shell(guard)
    assert misc.read_bytes()==confirmed
    switch=apply.replace('mode=install','mode=switch').replace('expected_slot='+stock,'expected_slot='+other).replace(digest(before),digest(confirmed))
    shell(switch,expect='SELECTED '+stock)
    assert misc.read_bytes()==before
    for p,h in keep.items():
        assert digest(p.read_bytes())==h
    print(stock,'OK: preflight, refusals, interrupted write, app, images, failure return, confirmation, normal reboot, switch, protected bytes')


def constant(name):
    return re.search(r'\b'+name+r'\s*=\s*"([0-9a-f]{64})"',Path('release.go').read_text())[1]


assert os.getuid()==0 and str(Path.cwd()).startswith('/build/scratch/y5-rehearse.')
original=bytearray(os.urandom(524288))
original[2048:2080]=b'\0AB0'+bytes(28)
sample=gzip.decompress(Path('build/sample.gz').read_bytes())
Path('sample.img').write_bytes(sample)
offset=(struct.unpack_from('<Q',sample,40)[0]+65535)&~65535
assert digest(sample[:offset])==constant('romSHA')
Path('overlay.ext4').write_bytes(sample[offset:])
call('e2fsck','-fn','overlay.ext4')
shadow=subprocess.check_output(['debugfs','-R','cat /upper/etc/shadow','overlay.ext4'])
assert shadow.startswith(b'root:$6$rounds=100000$')
for stock in 'ab':
    scenario(stock)
