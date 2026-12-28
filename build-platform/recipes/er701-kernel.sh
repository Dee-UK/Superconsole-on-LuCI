#!/bin/bash
set -euo pipefail
umask 022

B=/work/source
L="$B/linux"
O=/work/output
A="$SCBUILD_ARTIFACTS"
RAM=/er701/build-wifi-20261108-v1/rootfs.cpio

CONFIG_SHA=7dc203381674814c246f3775e03b897b40cea094865df28b9e901ec12ed2aff5
SYMVERS_SHA=1b57562ab61aa3201637f53e5a98239454250502404e3cd0d5871ffb4eb34ce4
EXPECTED_ABI=7929d3cb568323ff71827a687798be8d

export ARCH=arm64
export KBUILD_BUILD_USER=superconsole
export KBUILD_BUILD_HOST=er701-offline
export KBUILD_BUILD_VERSION=7
export KBUILD_BUILD_TIMESTAMP='Sun Nov 8 00:00:00 UTC 2026'
export SOURCE_DATE_EPOCH=0
export PAHOLE=/nonexistent/pahole

unset CROSS_COMPILE CC CXX LD AS HOSTCC HOSTCXX

echo "===== ER701 BUILD PREFLIGHT ====="
echo "Architecture: $(uname -m)"
test "$(uname -m)" = aarch64 || {
    echo "ERROR: incorrect architecture"
    exit 1
}

echo "Compiler: $(gcc -dumpfullversion)"
test "$(gcc -dumpfullversion)" = 15.2.0 || {
    echo "ERROR: incorrect GCC version"
    exit 1
}

test -e /lib/ld-musl-aarch64.so.1 || {
    echo "ERROR: Alpine musl runtime missing"
    exit 1
}

echo "Preflight checks passed"

gcc --version
ld --version
echo "Parallel compilation jobs: $SCBUILD_JOBS"

mkdir -p "$O" "$A"

cp "$B/abi-only.cpio" "$RAM"
cp "$B/artifacts/verified-kernel3/kernel.config" "$O/.config"

echo "$CONFIG_SHA  $O/.config" | sha256sum -c -

echo "===== CONFIGURATION ====="

make -C "$L" O="$O" PAHOLE="$PAHOLE" olddefconfig

echo "$CONFIG_SHA  $O/.config" | sha256sum -c -

RELEASE=$(make -s -C "$L" O="$O" PAHOLE="$PAHOLE" kernelrelease)
test "$RELEASE" = "6.18.44-er701-openwrt3"

echo "Kernel release: $RELEASE"
echo "===== COMPILATION START ====="
date -u

make -C "$L" O="$O" PAHOLE="$PAHOLE" \
    -j"$SCBUILD_JOBS" Image modules

echo "===== COMPILATION COMPLETE ====="
date -u

ACTUAL_SYMVERS=$(sha256sum "$O/Module.symvers" | awk '{print $1}')

ACTUAL_ABI=$(python3 - "$O" <<'PY'
import hashlib
import sys
from pathlib import Path
p = Path(sys.argv[1])
print(hashlib.sha256(
    (p / ".config").read_bytes() +
    (p / "Module.symvers").read_bytes()
).hexdigest()[:32])
PY
)

echo "Expected ABI: $EXPECTED_ABI"
echo "Actual ABI:   $ACTUAL_ABI"
echo "Expected symvers: $SYMVERS_SHA"
echo "Actual symvers:   $ACTUAL_SYMVERS"

echo "===== COLLECT ARTIFACTS ====="

cp "$O/.config" "$A/kernel.config"

for f in Module.symvers System.map vmlinux \
    modules.order modules.builtin modules.builtin.modinfo
do
    cp "$O/$f" "$A/$f"
done

cp "$O/arch/arm64/boot/Image" "$A/Image.abi-only"

printf '%s\n' "$RELEASE" > "$A/kernel.release"
printf '%s\n' "$ACTUAL_ABI" > "$A/kernel.abi"

gcc --version > "$A/compiler.txt"
ld --version > "$A/linker.txt"

find "$O" -type f -name '*.ko' | wc -l > "$A/module-count.txt"

cat > "$A/BUILD-STATUS.txt" <<STATUS
Kernel release: $RELEASE
Expected ABI: $EXPECTED_ABI
Actual ABI: $ACTUAL_ABI
Expected symvers: $SYMVERS_SHA
Actual symvers: $ACTUAL_SYMVERS
Initramfs: Empty diagnostic CPIO
Bootable firmware: NO
Hardware qualification: NOT PERFORMED
STATUS

echo "===== ABI QUALIFICATION ====="

echo "$CONFIG_SHA  $A/kernel.config" | sha256sum -c -
echo "$SYMVERS_SHA  $A/Module.symvers" | sha256sum -c -
test "$ACTUAL_ABI" = "$EXPECTED_ABI"
test "$(cat "$A/module-count.txt" | tr -d ' ')" = 110

echo "Result: ABI_MATCH" | tee -a "$A/BUILD-STATUS.txt"

echo "ER701_KERNEL_QUALIFICATION_PASS"
