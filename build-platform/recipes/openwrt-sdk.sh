#!/bin/bash
# Build the OpenWrt SDK natively (aarch64 host) from the pinned, verified fetch outputs.
# Offline: every source comes from the fetch build's dl archive (PKG_HASH-verified).
set -euo pipefail
umask 022

: "${OPENWRT_TAG:?}" "${SOURCE_DATE_EPOCH:?}"
S=/work/src
A="$SCBUILD_ARTIFACTS"
export HOME=/tmp TZ=UTC LC_ALL=C SOURCE_DATE_EPOCH
test "$(id -u)" != 0 || { echo "ERROR: must not run as root"; exit 1; }
test "$(uname -m)" = aarch64

cd "$S/openwrt"
test -d dl && test -f .config

# Go bootstrap seed (see openwrt-fetch.sh): same path as in .config, hash re-checked.
: "${GO_BOOTSTRAP_FILE:?}" "${GO_BOOTSTRAP_SHA256:?}"
echo "$GO_BOOTSTRAP_SHA256  dl/$GO_BOOTSTRAP_FILE" | sha256sum -c -
rm -rf /work/go-bootstrap && mkdir -p /work/go-bootstrap
tar -C /work/go-bootstrap -xzf "dl/$GO_BOOTSTRAP_FILE"
grep -q '^CONFIG_SDK=y' .config
make defconfig > "$A/defconfig.log" 2>&1
cp .config "$A/openwrt.config"

echo "===== tools and toolchain ====="
make -j"$SCBUILD_JOBS" tools/install toolchain/install > "$A/toolchain.log" 2>&1 || { tail -80 "$A/toolchain.log"; exit 1; }
# Target and every selected package (including Go 1.26 from lang/golang) compile
# natively. The root filesystem install and images are not part of the SDK: the SDK
# target depends only on the prepared staging directory (target/Makefile), and the
# rootfs install needs ownership changes that an unprivileged user namespace cannot
# make (fakeroot tolerates EPERM, not the EINVAL a user namespace returns).
echo "===== target and packages ====="
make -j"$SCBUILD_JOBS" target/compile package/compile > "$A/world.log" 2>&1 || {
    make -j1 V=s target/compile package/compile >> "$A/world.log" 2>&1 || { tail -120 "$A/world.log"; exit 1; }; }
echo "===== SDK ====="
make -j1 V=s target/sdk/compile > "$A/sdk.log" 2>&1 || { tail -120 "$A/sdk.log"; exit 1; }
gzip -9n "$A/sdk.log"

T=bin/targets/$(sed -n 's/^CONFIG_TARGET_BOARD="\(.*\)"/\1/p' .config)/$(sed -n 's/^CONFIG_TARGET_SUBTARGET="\(.*\)"/\1/p' .config)
sdk=$(ls "$T"/openwrt-sdk-*.tar.zst)
cp "$sdk" "$A/"
for f in config.buildinfo feeds.buildinfo version.buildinfo profiles.json; do
    [ -f "$T/$f" ] && cp "$T/$f" "$A/"
done
# Go built by OpenWrt itself (lang/golang): record it as evidence the SDK can build Go.
find bin/packages -name 'golang*.apk' -exec cp {} "$A/" \; || true
gzip -9n "$A"/toolchain.log "$A"/world.log
echo "===== SDK: $(basename "$sdk") ====="
