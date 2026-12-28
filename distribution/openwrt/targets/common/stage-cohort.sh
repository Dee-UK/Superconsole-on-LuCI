#!/bin/sh
# Stage one admitted kernel cohort into LINUX_DIR (ADR-0015). No compilation.
# The cohort was admitted by distribution/openwrt/tools/check-kernel-cohort.py
# before the build; this re-checks the files it uses against SHA256SUMS.
set -eu
cohort=$1 linux=$2 version=$3 karch=$4
[ -n "$cohort" ] && [ -f "$cohort/SHA256SUMS" ] || { echo "SC_KERNEL_COHORT not set or not a cohort" >&2; exit 1; }
( cd "$cohort" && grep -E '  (Image.gz|kernel.config|kernel.release|Module.symvers|modules.builtin|modules.builtin.modinfo|modules.order|modules.tar.gz)$' SHA256SUMS | sha256sum -c --quiet - )
[ "$(cat "$cohort/kernel.release")" = "$version" ] || { echo "cohort release $(cat "$cohort/kernel.release") != OpenWrt module release $version" >&2; exit 1; }
rm -rf "$linux"
mkdir -p "$linux/arch/$karch/boot" "$linux/include/config"
tar -C "$linux" --no-same-owner --no-overwrite-dir -xzf "$cohort/modules.tar.gz"
cp "$cohort/kernel.config" "$linux/.config"
cp "$cohort/Module.symvers" "$cohort/modules.builtin" "$cohort/modules.builtin.modinfo" "$cohort/modules.order" "$linux/"
cp "$cohort/kernel.release" "$linux/include/config/kernel.release"
cp "$cohort/Image.gz" "$linux/arch/$karch/boot/Image.gz"
gzip -dc "$cohort/Image.gz" > "$linux/arch/$karch/boot/Image"
# Archived releases are read-only; the build user needs a writable staging tree
# (OpenWrt writes .config.set and .vermagic beside the cohort files). Contents unchanged.
chmod -R u+w "$linux"
echo "staged cohort $(cat "$cohort/kernel.release"), $(tar -tzf "$cohort/modules.tar.gz" | grep -c '\.ko$') modules"
