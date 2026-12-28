#!/bin/bash
# Run inside a private, empty workspace in scbuild. No mounted router or live data.
set -euo pipefail
umask 022
sha256sum -c --quiet inputs.sha256
sdk=/build/scratch/y5-618-md1-6D1T63
apk=$(realpath "$sdk/sdk/staging_dir/host/bin/apk")
squash=$(realpath "$sdk/staging_dir/host/bin/mksquashfs4")
export SOURCE_DATE_EPOCH=1792273538
"$apk" --keys-dir "$PWD/keys" --no-network verify apks/*.apk
unsquashfs -no-progress -processors 2 -d root base.squashfs >/dev/null
# The early service and profile are installed by APK like the product files.
mkdir -p pkg/{etc/{init.d,rc.d,apk/keys},usr/libexec/{boot-success,y5-install},lib/boot-success}
install -m755 firmware/y5-install.init pkg/etc/init.d/y5-install
ln -s ../init.d/y5-install pkg/etc/rc.d/S02y5-install
ln -s ../init.d/superconsole-indicators pkg/etc/rc.d/S95superconsole-indicators
ln -s ../init.d/superconsole-indicators pkg/etc/rc.d/K10superconsole-indicators
install -m755 firmware/{start,slots.sh} pkg/usr/libexec/y5-install/
install -m755 check pkg/usr/libexec/boot-success/
install -m644 board.conf pkg/usr/libexec/y5-install/
install -Dm755 firmware/capability pkg/etc/uci-defaults/40-y5-radio
install -m644 keys/*.pem pkg/etc/apk/keys/
"$apk" mkpkg --files pkg --output y5-installer-start-1.0.0-r1.apk --info name:y5-installer-start --info version:1.0.0-r1 \
    --info arch:aarch64_generic --info description:'Y5 SSH installation boot confirmation' --info license:GPL-2.0-only
ln -s kernel/*.apk apks/*.apk .
"$apk" mkndx --allow-untrusted --output packages.adb kernel/*.apk apks/*.apk y5-installer-start-1.0.0-r1.apk
# Only the offline kernel packages and our local service lack APK signatures.
"$apk" --root "$PWD/root" --arch aarch64_generic --repositories-file /dev/null --repository "$PWD/packages.adb" \
    --no-network --no-cache --allow-untrusted add --no-scripts --upgrade \
    kernel=6.18.44~97677c4d8bdc7099c8cdd70a3f30abb0-r1 kernel-identity kmod-intree-tm1646 \
    $(grep '^kmod-' root/etc/apk/world) y5-installer-start native-ppe-status firewall4 \
    luci-app-superconsole luci-app-superconsole-heritage superconsole-core superconsole-indicators \
    superconsole-y5-front-panel superconsole-radiod superconsole-mipc-scan superconsole-cellular-netifd superconsole-t750-backend-y5
ls root/etc/uci-defaults root/etc/init.d root/etc/rc.d
find root -name '*.apk-new'
ls -l root/etc/superconsole
# The ROM alone must never allow an empty root password, even if overlay mounting fails.
grep -q '^root::' root/etc/shadow
sed -i 's/^root::/root:!:/' root/etc/shadow
test -L root/etc/rc.d/S02y5-install
test "$(find root/lib/modules -name '*.ko' | wc -l)" = 8
test -z "$(find root \( -name '*trial*' -o -name '*host_key*' -o -name 'authorized_keys' -o -name '*.apk-new' \))"
grep -qx '05a90f0d7f307d7936ea7ffea5c6e963a6092a6a3fc7c1aa4270fc82fc4fb5c7' root/lib/kernel-identity/notes.sha256
unset SOURCE_DATE_EPOCH
"$squash" root root.squashfs -noappend -no-xattrs -comp xz -b 262144 -root-mode 755 -all-root -all-time 1792273538 -mkfs-time 1792273538 -no-progress -processors 2
# Mount_root looks for an aligned ext4 filesystem with the OpenWrt ready marker.
# Only a fixed length salt + password verifier is personalised, in one data block.
mkdir -p overlay/upper/etc overlay/work
ln -s 2 overlay/.fs_state
python3 - <<'PY'
from pathlib import Path
import struct
s = Path('root.squashfs').read_bytes()
n = (struct.unpack_from('<Q', s, 40)[0] + 65535) & ~65535
assert len(s) <= n <= 56*1024**2
Path('root.img').write_bytes(s.ljust(n, b'\0'))
with open('tail.ext4','wb') as f:
    f.truncate(67108864-n)
p = Path('overlay/upper/etc/shadow')
marker = '!' * len('$6$rounds=100000$'+'x'*16+'$'+'x'*86)
p.write_text(Path('root/etc/shadow').read_text().replace('root:!:', 'root:'+marker+':'))
p.chmod(0o600)
PY
mkfs.ext4 -q -F -b 4096 -m 0 -d overlay -E lazy_itable_init=0,lazy_journal_init=0 tail.ext4
e2fsck -fn tail.ext4
cat tail.ext4 >> root.img
test "$(stat -c%s root.img)" = 67108864
gzip -n -6 root.img
sha256sum root.img.gz
