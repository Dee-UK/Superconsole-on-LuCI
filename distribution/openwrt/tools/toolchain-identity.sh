#!/bin/bash
# Print the identity a reusable OpenWrt tools/toolchain stage must match (ADR-0015,
# owner rule 27 Nov: reuse by verified identity, fail closed). Run in tree $1 after
# defconfig. Covers: the tree content that defines tools and toolchain (Makefiles,
# patches, source hashes), the build environment's package set, the absolute workspace
# path (OpenWrt staging artifacts are not relocatable), and every toolchain-relevant
# line of the effective configuration.
set -euo pipefail
T=$1
cd "$T"
tree=$( { find tools toolchain include scripts target/linux/generic/kernel-* rules.mk Makefile Config.in config \
            -type f 2>/dev/null | LC_ALL=C sort | xargs -d '\n' sha256sum; } | sha256sum | cut -c1-64)
env=$( { cat /etc/os-release; dpkg-query -W -f '${Package} ${Version} ${Architecture}\n' 2>/dev/null | LC_ALL=C sort; } | sha256sum | cut -c1-64)
cfg=$(grep -E '^(CONFIG_(ARCH|CPU_TYPE|TARGET_ARCH_PACKAGES|TARGET_OPTIMIZATION|TARGET_SUFFIX|GCC_|BINUTILS_|LIBC|MUSL|GDB|TOOLCHAIN|EXTERNAL_TOOLCHAIN|BUILD_ALL_HOST_TOOLS|USE_|SOFT_FLOAT|HAS_FPU|ARCH_64BIT|aarch64|LINUX_[0-9]|KERNEL_GIT|DEVEL|CCACHE|BUILD_LOG|EXTRA_OPTIMIZATION|SSP_|PKG_|FORTIFY|PKG_ASLR|STRIP))' .config | LC_ALL=C sort | sha256sum | cut -c1-64)
printf 'schema=1\ntree=%s\nenvironment=%s\nworkspace=%s\nconfig=%s\n' "$tree" "$env" "$T" "$cfg"
