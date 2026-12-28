#!/bin/bash
# Build the heritage app from a pinned git tree. Use the E5 SDK profile and its
# private RPATH libraries, without replacing either native stock library.
set -euo pipefail
cd "$(dirname "$0")"
repo=${1:?heritage repository}
image=${2:?admitted E5 root.squashfs}
mkdir -p build
src=$(mktemp -d "$PWD/build/legacy.XXXXXXXX")
git -C "$repo" archive 6879e23a0d5251871853cb7c0a0bcd60b2b89824 scripts/build-release.py packages/luci-app-superconsole \
    device/radio device/y5-radio-lock vendor/lua-5.1.5 device/native-session device/cutover-run.c device/diagnostic-run.c lib \
    ':(exclude)packages/luci-app-superconsole/root/etc/init.d/y5-ssh' | tar -xf - -C "$src"
echo "0483919be1167a3a0b6d4313769d900d9a781b220a0bf354d0a606f4222ef907  $image" | shasum -a 256 -c -
sdk=usr/lib/e5-radio/e5-modem-compat/lib
root=$src/packages/luci-app-superconsole/root
mkdir -p "$root/$sdk"
for name in libqlril.so libqlnet.so; do
    unsquashfs -cat "$image" "$sdk/$name" > "$root/$sdk/$name"
done
lock=usr/lib/lua/superconsole/radio_flock.so
# OpenWrt 25's RELR object cannot be loaded by the stock musl dynamic linker.
# Use the stock libc stack protector symbols. There is no standalone libssp.
aarch64-linux-musl-gcc -std=c11 -O2 -Wall -Wextra -Werror -fPIC -shared \
    -fstack-protector-strong -D_FORTIFY_SOURCE=2 -Wl,-z,relro,-z,now,--build-id=none \
    -I"$src/vendor/lua-5.1.5/src" "$src/device/y5-radio-lock/radio-flock.c" \
    -nodefaultlibs -lc -lgcc -o "$root/$lock"
echo "908b1e283400515557316184fa8ca36fbf1b5280925715bb8d00ef139e1f3c49  $root/$lock" | shasum -a 256 -c -
cat > "$src/cc" <<'END'
#!/bin/sh
exec aarch64-linux-musl-gcc -DRADIO_PROFILE_E5 "$@"
END
chmod 755 "$src/cc"
cp postinst "$src/packages/luci-app-superconsole/control/postinst"
python3 -I radio.py "$src"
SUPERCONSOLE_RADIO_CC="$src/cc" python3 "$src/scripts/build-release.py" --version 0.3.17-3.e5.1 --output outputs/app.ipk
cp "$src/outputs/app.ipk" build/app.ipk
shasum -a 256 "$src/work/release-package/data/usr/share/superconsole/FILES.sha256"
echo "c694c92293df4caf4ed991025e9a11a0eb0bd9d4d084ab2abd6a2474795185fc  build/app.ipk" | shasum -a 256 -c -
