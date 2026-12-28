#!/bin/bash
# Prepare the isolated ARM64 test using only simulated NAND. Never run on hardware.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
e5=${1:?path to E5 flash-tool with its private stockroot rehearsal fixture}
export COPYFILE_DISABLE=1 LIMA_HOME="${LIMA_HOME:-$HOME/SuperConsole/lima}"
t="$PWD/build/wired-trial"
test -f "$t/fixture/finish"
test -d "$e5/build/stockroot"
echo "011325951a437fd40b68d383d43f57256f4a4645c3a14dde74e27ba11d19d5eb  $e5/build/boot.stock" | shasum -a 256 -c -
python3 - "$e5/rehearse.py" "$t" <<'PY'
from pathlib import Path
import hashlib,sys,json
d=Path(sys.argv[2]); s,rest=Path(sys.argv[1]).read_text().split("pin='0c4a",1)
raw=(d/'fixture/rootfs_a.ubi').read_bytes()
p=json.loads(Path('build/local/internal/owner/wired.json').read_text())
assert hashlib.sha256(raw).hexdigest()==p['final']
rom=b''.join(raw[i+8192:i+262144] for i in range(524288,len(raw),262144))[:p['romSize']]
assert hashlib.sha256(rom).hexdigest()==p['romSHA']
(d/'rom.squashfs').write_bytes(rom)
assert s.count('12394496') == 2
s=s.replace('12394496',str(p['romSize']))
s+="""
run('wired-check','READY b')
assert not (root/'history').exists()
put('dev/mtd3ro',records('b')[:-262144]+records('a')[-262144:])
run('wired-apply','inconsistent',False)
put('dev/mtd3ro',records('b'))
orig=(root/'stage/owner.pub').read_bytes()
put('stage/owner.pub','corrupt')
run('wired-apply','owner.pub',False)
assert not (root/'history').exists()
put('stage/owner.pub',orig)
for fault,error in [('badroot','/dev/ubi3_0'),('badboot','/dev/mtd27ro')]:
    put(fault,'1')
    run('wired-apply',error,False)
    assert (root/'dev/mtd3ro').read_bytes()==records('b')
    (root/fault).unlink()
    shutil.rmtree(root/'stage/config')
    if (root/'stage/data').exists():(root/'stage/data').rmdir()
    shutil.copyfile('boot.stock',root/'dev/mtd27ro')
out=run('wired-apply','SELECTED a')
assert out.count('AKEY ')==1
assert (root/'dev/mtd3ro').read_bytes()==records('a')
assert (root/'dev/mtd40ro').read_bytes()==Path('boot.stock').read_bytes()
assert not (root/'etc/openwrt-return').exists()
assert not (root/'etc/init.d/openwrt-return').exists()
with tarfile.open(root/'saved') as cfg:
    assert set(cfg.getnames())=={'etc/config/boot_success','etc/shadow','etc/dropbear/authorized_keys','etc/dropbear/dropbear_ed25519_host_key'}
    assert cfg.extractfile('etc/dropbear/authorized_keys').read()==orig
    assert cfg.getmember('etc/dropbear/dropbear_ed25519_host_key').mode==0o600
run('wired-restart','RESTART')
print('PASS: simulated A installation with stock ARM64 tools; verified config, keys, selector, refusal on mismatched boot records, corrupt upload and both bad readbacks, no B installation')
"""
s+="""
put('kernel','6.18.44-sc-mt6890.5')
put('proc/cmdline','bootslot=a')
put('sys/class/ubi/ubi0/mtd_num','29')
shutil.copyfile(root/'static',root/'dev/ubi0_0')
put('tmp/run/boot-success.json','{"state":"acknowledged"}')
if not (root/'usr/bin/readlink').exists(): (root/'usr/bin/readlink').symlink_to('../../bin/busybox')
binary_dir='usr/lib/e5-modem/e5-modem-compat/bin'
(root/binary_dir).mkdir(parents=True,exist_ok=True)
# Match the stock chroot harness's procfs fixture for musl realpath.
(root/'proc/self/fd').mkdir(parents=True,exist_ok=True)
(root/'proc/self/fd/3').symlink_to('/'+binary_dir)
put('etc/config/e5radio','0')
mock('sbin/uci','''case "$*" in
"-q get e5radio.main.enabled") cat /etc/config/e5radio;;
"-q changes e5radio") exit 0;;
"set e5radio.main.enabled=1") echo 1 >/etc/config/e5radio;;
"commit e5radio") exit 0;;
*) exit 2;;
esac''')
mock('etc/init.d/e5-radio','echo "$1" >>/radiohistory')
saved=(root/'stage/atcid').read_bytes()
put('stage/atcid','bad')
run('finish','atcid',False)
assert not (root/'radiohistory').exists()
put('stage/atcid',saved)
run('finish','RADIO PROVISIONED')
run('finish','RADIO PROVISIONED')
assert (root/'radiohistory').read_text().splitlines()==['start']
for n in ['atcid','ql_ril_service']:
    assert (root/binary_dir/n).read_bytes()==(root/'stage'/n).read_bytes()
put(binary_dir+'/atcid','changed',0o755)
run('finish','atcid',False)
assert (root/'dev/mtd40ro').read_bytes()==Path('boot.stock').read_bytes()
print('PASS: provisioning readback, corrupt source/installed file refusal and idempotent replay; supervisor invocation mocked')
"""
(d/'rehearse.py').write_text(s)
PY
tar --no-xattrs -cf - -C "$t" fixture rehearse.py rom.squashfs -C "$e5/build" stockroot boot.stock | limactl shell --workdir /tmp scbuild bash -c 'set -eu; umask 077; cd "$(mktemp -d /build/scratch/e5-wired.XXXXXXXX)"; tar -xf -; sudo python3 -B rehearse.py'
