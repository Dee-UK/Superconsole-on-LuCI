#!/bin/bash
# Qualify APK rootfs ownership under the existing unprivileged build sandbox.
# This is an installation fixture, not a bootable firmware image.
set -euo pipefail
umask 022
A="$SCBUILD_ARTIFACTS"
SDK=$(find /work/sdk -mindepth 1 -maxdepth 1 -type d -name 'openwrt-sdk-*')
export STAGING_DIR_HOST="$SDK/staging_dir/host"
export APK="$SDK/staging_dir/host/bin/apk"
FAKEROOT="$SDK/staging_dir/host/bin/fakeroot"
mkdir -p /work/stub/files
"$APK" mkpkg -I name:libc -I version:1-r0 -I arch:aarch64_generic \
  -I description:rootfs-test-fixture-only -I license:none -I origin:fixture \
  --files /work/stub/files -o /work/stub/libc.apk
cat > /work/install-check.sh <<'SH'
#!/bin/bash
set -euo pipefail
root=$1
mkdir -p "$root"
# Deliberately no --usermode: exercise the image builder's root-ownership path.
"$APK" --root "$root" --initdb --no-scripts --arch aarch64_generic \
  --allow-untrusted --no-network --no-cache add /work/stub/libc.apk /work/radio/radiod.apk
stat -c '%u:%g %a %n' "$root/usr/sbin/superconsole-radiod"
test "$(stat -c '%u:%g' "$root/usr/sbin/superconsole-radiod")" = 0:0
tar --sort=name --mtime=@0 --numeric-owner -cf "$root.tar" -C "$root" .
SH
set +e
"$FAKEROOT" /bin/bash /work/install-check.sh /work/baseline > "$A/baseline.log" 2>&1
baseline=$?
set -e
printf '%s\n' "$baseline" > "$A/baseline-exit.txt"
FAKEROOTDONTTRYCHOWN=1 "$FAKEROOT" /bin/bash /work/install-check.sh /work/candidate > "$A/candidate.log" 2>&1 || { cat "$A/candidate.log"; exit 1; }
python3 - "$A" <<'PYTEST'
import json, tarfile, sys
from pathlib import Path
root=Path('/work/candidate')
with tarfile.open('/work/candidate.tar') as archive:
    files=archive.getmembers()
    assert files
    assert all(m.uid==0 and m.gid==0 for m in files), 'archive ownership is not root'
    binary=archive.getmember('./usr/sbin/superconsole-radiod')
    assert binary.mode == 0o755 and binary.size > 0
    assert archive.extractfile(binary).read() == (root/'usr/sbin/superconsole-radiod').read_bytes()
Path(sys.argv[1], 'rootfs-check.json').write_text(json.dumps({
    'passed':True,'entries':len(files),'all_archive_owners_root':True,
    'fakeroot_dont_try_chown':True,'no_usermode':True,
    'libc_is_test_fixture':True,'bootable_product':False,'device_access':False},indent=2)+'\n')
PYTEST
printf '%s\n' 'Native APK ownership installation fixture: PASS; not a product rootfs or firmware image' > "$A/BUILD-STATUS.txt"
