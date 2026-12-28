"""Run the Go-generated SSH scripts in a private ARM64 chroot with no device nodes."""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import time
import tarfile

root = Path('stockroot')
def put(name, data, mode=0o644):
    p = root / name
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.is_symlink():
        p.unlink()
    p.write_bytes(data if isinstance(data, bytes) else data.encode())
    p.chmod(mode)

def mock(name, body):
    put(name, '#!/bin/sh\nset -e\n'+body+'\n', 0o755)

def shell(body, expect='', ok=True):
    result = subprocess.run(['chroot', root, '/bin/sh', '-s'], input=body, text=True,
                            env={'PATH': '/usr/sbin:/usr/bin:/sbin:/bin'}, capture_output=True, timeout=90)
    if (result.returncode == 0) != ok or expect not in result.stdout + result.stderr:
        raise AssertionError((result.returncode,result.stdout[-600:],result.stderr[-850:]))
    return result.stdout

def run(name, expect='', ok=True):
    body = Path('fixture', name).read_text()
    # Only the three emulated identities differ. Check actual tools and payloads.
    for pin, filename in [
        ('180b043553c698e78269531981e94040cd33b1e5c2e755b91f3c407797406638','dev/ubi0_0'),
        ('0c4a430f2473e16e24aad08826afd8aeed376355085de1f12bfe5c52e1ae2065','sbin/quec_bootctrl'),
        ('88c850cbcbfcf478551e42786687ec409efe47fce69642f3b775d0fdba33ff67','sys/kernel/notes')]:
        body=body.replace(pin,hashlib.sha256((root/filename).read_bytes()).hexdigest())
    return shell('cd /stage\n'+body,expect,ok)

def records(slot):
    v=bytearray(1048576)
    rec='0e0001000f000100' if slot=='b' else '0f0001000e000100'
    for i in range(4):
        pos=2048+i*262144
        v[pos:pos+16]=bytes.fromhex('00414230ffffffff'+rec)
    return bytes(v)

assert os.getuid()==0 and not (root/'dev').exists()
for d in ['tmp/run','proc','overlay','data','etc/init.d','tmp/lock','sys/kernel','usr/sbin']:
    (root/d).mkdir(parents=True,exist_ok=True)
(root/'var').symlink_to('tmp')
for n in 'sh cat grep cp mv mkdir rm rmdir chmod chgrp sync sleep kill ls mktemp gzip gunzip tar ln sed dd date touch chown'.split():
    (root/'bin'/n).symlink_to('busybox')
shutil.copytree('fixture',root/'stage')
for n in ['null','mtd27','mtd29','ubi_ctrl','ubi3_1']:
    put('dev/'+n,'')
for n in ['server.crt','server.key']:
    put('etc/web/conf/'+n,'dummy')
for n in ['etc/init.d/rpcd','etc/init.d/memohi','bin/sync','bin/pidof','sbin/reboot']:
    mock(n,'exit 1' if n.endswith('pidof') else 'echo '+n+' >> /history')
mock('bin/df','echo "fs 999999 123 98000 1% /"')
mock('bin/uname','cat /kernel')
mock('sbin/uci','echo 192.168.8.1')
mock('bin/umount','if [ -f "$1/sysupgrade.tgz" ]; then mv "$1/sysupgrade.tgz" /saved; fi')
mock('bin/mount','''case "$1" in
-o) cp "$3" "$4" ;;
-r) cp /saved "$5/sysupgrade.tgz" ;;
esac''')
mock('etc/rc.common','''[ "$2" = start ] || exit 0
. "$1"
procd_open_instance() { :; }
procd_set_param() { :; }
procd_close_instance() { :; }
start_service''')
put('lib/functions/network.sh','network_get_device() { dev=br-lan; }\nnetwork_get_ipaddr() { ip=192.168.8.1; }\n')
put('etc/passwd','root:x:0:0:root:/root:/bin/sh\n')
put('sys/kernel/notes','test')
put('dev/urandom',os.urandom(262144))
put('rom/etc/config/dropbear',(root/'etc/config/dropbear').read_bytes())
put('kernel','5.4.238')
put('proc/mounts','/dev/root /rom squashfs ro,relatime 0 0\nubi0:rootfs_data /overlay ubifs rw,relatime 0 0\n')
put('proc/cmdline','ubi.mtd=42 bootslot=b')
put('dev/ubi0_0','stock')
put('dev/mtd3ro',records('b'))
put('rec-a',records('a'))
put('rec-b',records('b'))
for n in [27,40]:
    shutil.copyfile('boot.stock',root/f'dev/mtd{n}ro')
for i,name,size,off in [(3,'misc',1,0x700000),(27,'boot_a',32,0x11500000),(29,'rootfs_a',64,0x13600000),
                         (40,'boot_b',32,0x1db00000),(42,'rootfs_b',64,0x1fc00000)]:
    for k,v in dict(name=name,size=size*1048576,offset=off,writesize=4096,erasesize=262144,bad_blocks=0).items():
        put(f'sys/class/mtd/mtd{i}/'+k,str(v))
for k,v in [('0/mtd_num',42),('0_0/name','rootfs'),('0_1/name','rootfs_data')]:
    put('sys/class/ubi/ubi'+k,str(v))
for k,v in [('3/mtd_num',29),('3_0/name','rootfs'),('3_1/name','rootfs_data'),('3_0/type','static'),('3_1/type','dynamic'),
            ('3_0/data_bytes',12394496),('3/reserved_for_bad',8),('3/avail_eraseblocks',72),('3/total_eraseblocks',256)]:
    put('template/ubi'+k,str(v))
put('static',Path('rom.squashfs').read_bytes().ljust(12394496,b'\0'))
mock('usr/sbin/ubiformat','[ "$*" = "/dev/mtd29 -y -q -f rootfs_a.ubi" ]; echo format >>/history')
mock('usr/sbin/ubiattach','''cp -r /template/* /sys/class/ubi/
case "$*" in
"/dev/ubi_ctrl -m 29 -d 3") cp /static /dev/ubi3_0 ;;
"/dev/ubi_ctrl -m 42 -d 3") echo 42 >/sys/class/ubi/ubi3/mtd_num; cp /dev/ubi0_0 /dev/ubi3_0 ;;
*) exit 1 ;;
esac
if [ -e /badroot ]; then echo damaged >/dev/ubi3_0; fi''')
mock('usr/sbin/ubidetach','[ "$*" = "-d 3" ]; rm -r /sys/class/ubi/ubi3*')
mock('sbin/mtd','''[ "$*" = "-q write boot_a.img boot_a" ]; echo boot >>/history
cp boot_a.img /dev/mtd27ro
if [ -e /badboot ]; then echo damaged >/dev/mtd27ro; fi''')
mock('sbin/quec_bootctrl','[ "$*" = "-F" ]; if grep -q bootslot=a /proc/cmdline; then cp /rec-b /dev/mtd3ro; else cp /rec-a /dev/mtd3ro; fi')
mock('usr/libexec/boot-fallback/slots','''case "$*" in
status) echo '{"next":"a"}' ;;
"next b") cp /rec-b /dev/mtd3ro ;;
*) exit 1 ;;
esac''')
pin='0c4a430f2473e16e24aad08826afd8aeed376355085de1f12bfe5c52e1ae2065'
put('stage/install.sh',(root/'stage/install.sh').read_text().replace(pin,hashlib.sha256((root/'sbin/quec_bootctrl').read_bytes()).hexdigest()))
source=Path('fixture/install-apply-a')
source.write_text(source.read_text().replace(hashlib.sha256(Path('fixture/install.sh').read_bytes()).hexdigest(),
                                            hashlib.sha256((root/'stage/install.sh').read_bytes()).hexdigest()))
run('install-check-a','READY b')
for path,value,error in [('proc/cmdline','bootslot=a ubi.mtd=29','mtd_num'),('proc/cmdline','bootslot=b ubi.mtd=29','MTD42'),
                        ('proc/mounts','/dev/root /rom squashfs ro,relatime 0 0\ntmpfs /overlay tmpfs rw','persistent'),('sys/class/mtd/mtd29/bad_blocks','1','bad_blocks'),
                        ('dev/mtd3ro',records('b')[:-262144]+records('a')[-262144:],'inconsistent'),
                        ('stage/boot_a.img','truncated','unexpected contents'),('stage/sysupgrade.tgz','wrong','unexpected contents')]:
    prior=(root/path).read_bytes()
    put(path,value)
    run('install-apply-a',error,False)
    put(path,prior)
assert not (root/'history').exists()
print('Read-only and seven pre-write refusals passed',flush=True)
put('proc/cmdline','bootslot=a ubi.mtd=29')
put('sys/class/ubi/ubi0/mtd_num','29')
put('dev/mtd3ro',records('a'))
run('install-check-a','PREPARE b')
assert not (root/'history').exists()
run('install-apply-a','only preparation',False)
put('badroot','1')
run('install-prepare-b','unrecognised E5 stock ROM',False)
assert (root/'dev/mtd3ro').read_bytes()==records('a')
(root/'badroot').unlink()
run('install-prepare-b','STOCK-B ')
assert (root/'dev/mtd3ro').read_bytes()==records('b')
with tarfile.open(root/'saved') as cfg:
    assert set(cfg.getnames())=={'etc/config/dropbear','etc/dropbear/authorized_keys','etc/dropbear/sc-b-host'}
    assert b"option PasswordAuth 'off'" in cfg.extractfile('etc/config/dropbear').read()
    assert b"E5-stock-B-owner" in cfg.extractfile('etc/dropbear/authorized_keys').read()
run('install-restart-b','RESTART')
assert 'format' not in (root/'history').read_text()
put('proc/cmdline','bootslot=b ubi.mtd=42')
put('sys/class/ubi/ubi0/mtd_num','42')
run('install-check-a','READY b')
print('A to B preparation, real stock Dropbear host key, settings and selector passed',flush=True)
for fault,error in [('badroot','/dev/ubi3_0'),('badboot','/dev/mtd27ro')]:
    put(fault,'1')
    run('install-apply-a',error,False)
    assert (root/'dev/mtd3ro').read_bytes()==records('b')
    (root/fault).unlink()
    shutil.copyfile('boot.stock',root/'dev/mtd27ro')
print('Both corrupt readbacks kept B selected',flush=True)
run('install-apply-a','SELECTED a')
assert (root/'saved').read_bytes()==Path('fixture/sysupgrade.tgz').read_bytes()
run('install-restart-a','RESTART')
put('kernel','6.18.44-sc-mt6890.5')
put('proc/cmdline','bootslot=a')
put('sys/class/ubi/ubi0/mtd_num','29')
shutil.copyfile(root/'static',root/'dev/ubi0_0')
run('switch-apply-b','acknowledged',False)
put('tmp/run/boot-success.json','{"state":"acknowledged"}')
run('status-check-a','acknowledged')
run('switch-apply-b','SELECTED b')
put('kernel','5.4.238')
put('proc/cmdline','bootslot=b ubi.mtd=42')
put('sys/class/ubi/ubi0/mtd_num','42')
put('dev/ubi0_0','stock')
run('app-check-a','Verified stock B')
shell('set -e\n/usr/libexec/rpcd/superconsole.openwrt list\n/usr/libexec/rpcd/superconsole.radio list\nlua -e "require \'superconsole.radio_runtime\'; require \'superconsole.radio_control\'; require(\'superconsole.radio_lock\').with_lock(function() return true end)"\n','get_radio')
# Exercise the real listener on loopback, with a private ubus socket.
# This musl uses a procfs readlink for realpath("/www").

(root/'proc/self/fd').mkdir(parents=True)
(root/'proc/self/fd/4').symlink_to('/www')
(root/'tmp/run/ubus').mkdir(exist_ok=True)
bus=subprocess.Popen(['chroot', root, '/sbin/ubusd'],stdin=subprocess.DEVNULL)
try:
    time.sleep(0.3)
    shell('sh /stage/listener </dev/null\n','READY')
finally:
    bus.terminate()
    bus.wait(timeout=10)
run('switch-apply-a','SELECTED a')
assert (root/'dev/mtd40ro').read_bytes()==Path('boot.stock').read_bytes()
print('Stock opkg install and Lua, UBI/settings, boot, restart and slot round trip passed')
