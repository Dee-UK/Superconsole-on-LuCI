#!/bin/bash
# Stage the common SoC-family target into the pinned tree and check that OpenWrt
# accepts it (ADR-0015): target metadata, aarch64_generic package arch, the device
# profile and the common selections survive defconfig twice. Also admits the kernel
# cohort. No compilation, no image. Fast gate before a full distribution build.
set -euo pipefail
A="$SCBUILD_ARTIFACTS"
P=/work/product/src
D="$P/distribution/openwrt"
T=/work/tree/openwrt
: "${SC_TARGET:?}" "${SC_DEVICE:?}" "${SC_FEATURES:?}"
export HOME=/tmp LC_ALL=C TZ=UTC SOURCE_DATE_EPOCH=1792282260
python3 -I "$D/tools/check-locks.py" --root "$P" --tree "$T" > "$A/locks.json"
python3 -I "$D/tools/check-kernel-cohort.py" /work/kernel/cohort --features "$SC_FEATURES" > "$A/kernel-cohort-admission.json" \
  || { cat "$A/kernel-cohort-admission.json"; exit 1; }
rm -rf "$T/target/linux/$SC_TARGET" "$T/target/linux/superconsole-common"
cp -R "$D/targets/common" "$T/target/linux/superconsole-common"
cp -R "$D/targets/$SC_TARGET" "$T/target/linux/$SC_TARGET"
test ! -e "$T/target/linux/superconsole-common/Makefile"
printf 'CONFIG_TARGET_%s=y\nCONFIG_TARGET_%s_%s=y\nCONFIG_TARGET_%s_%s_DEVICE_%s=y\n' "$SC_TARGET" "$SC_TARGET" "${SC_SUBTARGET:-generic}" "$SC_TARGET" "${SC_SUBTARGET:-generic}" "$SC_DEVICE" > /work/target.config
FRAGS="/work/target.config $D/common-config/base.config $D/common-config/luci.config"
python3 -I "$D/tools/compose-config.py" $FRAGS --output "$T/.config"
cd "$T"
make defconfig > "$A/defconfig-first.log" 2>&1 || { tail -60 "$A/defconfig-first.log"; exit 1; }
python3 -I "$D/tools/check-kconfig-diagnostics.py" "$A/defconfig-first.log" .config > "$A/defconfig-diagnostics.json" \
  || { cat "$A/defconfig-diagnostics.json"; exit 1; }
python3 -I "$D/tools/compose-config.py" $FRAGS --check .config > "$A/required-selections.txt"
cp .config "$A/openwrt.config"
make defconfig > "$A/defconfig-repeat.log" 2>&1
cmp .config "$A/openwrt.config"
./scripts/diffconfig.sh > "$A/openwrt.diffconfig"
arch=$(sed -n 's/^CONFIG_TARGET_ARCH_PACKAGES="\(.*\)"/\1/p' .config)
[ "$arch" = aarch64_generic ] || { echo "package arch $arch, ADR-0007 requires aarch64_generic"; exit 1; }
grep -E '^CONFIG_(TARGET_BOARD|TARGET_ARCH_PACKAGES|LINUX_6_12|TARGET_ROOTFS_SQUASHFS)' .config > "$A/target-identity.txt"
grep -o 'CONFIG_PACKAGE_kmod-[^=]*=y' .config | sort > "$A/selected-kmods.txt" || true
printf '%s\n' "Target $SC_TARGET device $SC_DEVICE accepted: $arch, selections retained, defconfig stable" \
  'Kernel cohort admitted for package composition. No compilation or image; only exact known upstream Kconfig cycles accepted (defconfig-diagnostics.json)' > "$A/BUILD-STATUS.txt"
