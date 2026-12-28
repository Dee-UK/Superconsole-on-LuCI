#!/bin/bash
set -euo pipefail
umask 022

B=/work/source
L="$B/linux"
O=/work/output
A="$SCBUILD_ARTIFACTS"

CONFIG_SHA=3e0734a7021db05ab1c2c42c739fd091741fa61985a00baa47c6e11baf6d3275
OLD_SYMVERS=6e39885d4560b26174836a5e2c7dc781e02ea65523a69e4b26482499d4725047

export ARCH=arm64
export KBUILD_BUILD_USER=superconsole
export KBUILD_BUILD_HOST=e5-scbuild
export KBUILD_BUILD_VERSION=1
export KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026'
export SOURCE_DATE_EPOCH=0

unset CROSS_COMPILE CC CXX LD AS HOSTCC HOSTCXX

echo "===== E5 GCC15 PREFLIGHT ====="
test "$(uname -m)" = aarch64
test "$(gcc -dumpfullversion)" = 15.2.0

gcc --version
ld --version

mkdir -p "$O" "$A"

echo "$CONFIG_SHA  $B/reference/kernel.config" |
    sha256sum -c -

echo "$OLD_SYMVERS  $B/reference/Module.symvers" |
    sha256sum -c -

cp "$B/reference/kernel.config" "$O/.config"

"$L/scripts/config" --file "$O/.config" \
    --set-str INITRAMFS_SOURCE "${SC_KERNEL_INITRAMFS:-$B/bootstrap94.private.cpio}"

echo "===== LZMA HEADER COMPATIBILITY ====="

python3 - "$L" <<'PATCHPY'
from pathlib import Path
import sys
import difflib
import os

root = Path(sys.argv[1])
changes = {
    "include/linux/lzma/Types.h": (
        "#include <stddef.h>",
        "#include <linux/types.h>\\n#include <linux/stddef.h>"
    ),
    "lib/lzma/LzmaDec.c": (
        "#include <string.h>",
        "#include <linux/string.h>"
    ),
    "lib/lzma/LzFind.c": (
        "#include <string.h>",
        "#include <linux/string.h>"
    ),
    "lib/lzma/LzmaEnc.c": (
        "#include <string.h>",
        "#include <linux/string.h>"
    )
}

diffs = []
for name, (old, new) in changes.items():
    p = root / name
    before = p.read_text()
    assert before.count(old) == 1, name
    after = before.replace(old, new.replace("\\n", "\n"))
    p.write_text(after)
    diffs.extend(difflib.unified_diff(
        before.splitlines(True),
        after.splitlines(True),
        fromfile="a/" + name,
        tofile="b/" + name
    ))

report = "".join(diffs)
print(report)
(Path(os.environ["SCBUILD_ARTIFACTS"]) /
 "kernel-source-compatibility.diff").write_text(report)
PATCHPY

echo "===== LZMA INCLUDE PATH PORTABILITY ====="

python3 - "$L" <<'PATCHPY'
from pathlib import Path
import sys
import difflib
import os

root = Path(sys.argv[1])

changes = {
    "lib/lzma/Makefile": [
        ("EXTRA_CFLAGS += -Iinclude/linux -Iinclude/linux/lzma -include types.h",
         "# Kernel-native headers; no legacy relative include paths")
    ],
    "lib/lzma/LzFind.c": [
        ('#include "LzFind.h"', '#include <linux/lzma/LzFind.h>'),
        ('#include "LzHash.h"', '#include <linux/lzma/LzHash.h>')
    ],
    "lib/lzma/LzmaDec.c": [
        ('#include "LzmaDec.h"', '#include <linux/lzma/LzmaDec.h>')
    ],
    "lib/lzma/LzmaEnc.c": [
        ('#include "LzmaEnc.h"', '#include <linux/lzma/LzmaEnc.h>'),
        ('#include "LzFind.h"', '#include <linux/lzma/LzFind.h>')
    ]
}

diffs = []

for name, replacements in changes.items():
    p = root / name
    before = p.read_text()
    after = before

    for old, new in replacements:
        assert after.count(old) == 1, (name, old)
        after = after.replace(old, new)

    p.write_text(after)

    diffs.extend(difflib.unified_diff(
        before.splitlines(True),
        after.splitlines(True),
        fromfile="a/" + name,
        tofile="b/" + name
    ))

report = "".join(diffs)
print(report)

with (Path(os.environ["SCBUILD_ARTIFACTS"]) /
      "kernel-source-compatibility.diff").open("a") as f:
    f.write(report)

PATCHPY

echo "===== CONFIGURE FOR GCC15 ====="

echo "===== PRESERVE PERSISTENT94 CONFIG POLICY ====="

"$L/scripts/config" --file "$O/.config" \
    --disable RELR \
    --disable GCC_PLUGINS



if [ -n "${SC_KERNEL_CONFIG_FRAGMENT:-}" ]; then
    test -f "$SC_KERNEL_CONFIG_FRAGMENT"
    (cd "$O"; "$L/scripts/kconfig/merge_config.sh" -m -O "$O" "$O/.config" "$SC_KERNEL_CONFIG_FRAGMENT")
fi

make -C "$L" O="$O" olddefconfig

diff -u --label reference/kernel.config --label output/.config "$B/reference/kernel.config" "$O/.config" \
    > "$A/config-migration.diff" || test "$?" = 1

cat "$A/config-migration.diff"

RELEASE=$(make -s -C "$L" O="$O" kernelrelease)
echo "Kernel release: $RELEASE"
test "$RELEASE" = "6.12.112"

echo "===== LZMA COMPILATION PREFLIGHT ====="

make -C "$L" O="$O" -j"$SCBUILD_JOBS" lib/lzma/
make -C "$L" O="$O" -j"$SCBUILD_JOBS" fs/jffs2/compr_lzma.o

echo "LZMA_PREFLIGHT_PASS"

echo "===== CLEAN GCC15 COMPILATION ====="

date -u
make -C "$L" O="$O" -j"$SCBUILD_JOBS" Image.gz modules
date -u

echo "===== COLLECT ARTIFACTS ====="

cp "$O/.config" "$A/kernel.config"
cp "$O/Module.symvers" "$A/Module.symvers"
cp "$O/System.map" "$A/System.map"
cp "$O/arch/arm64/boot/Image.gz" "$A/Image.gz"

printf '%s\n' "$RELEASE" > "$A/kernel.release"

gcc --version > "$A/compiler.txt"
ld --version > "$A/linker.txt"

echo "===== MODULE ABI COMPARISON ====="

python3 - "$B/reference/Module.symvers" \
    "$O/Module.symvers" <<'PY' | tee "$A/abi-comparison.txt"
import sys

def read(path):
    return {
        fields[1]: tuple(fields[:1] + fields[2:])
        for line in open(path)
        if len(fields := line.split()) >= 3
    }

a, b = map(read, sys.argv[1:])

changed = sorted(k for k in a.keys() & b.keys()
                 if a[k] != b[k])

print("Original symbols:", len(a))
print("New symbols:", len(b))
print("Removed symbols:", len(a.keys() - b.keys()))
print("Added symbols:", len(b.keys() - a.keys()))
print("Changed symbol records:", len(changed))

for k in changed[:100]:
    print(k, a[k], "->", b[k])

print("Symbol records identical:", a == b)
PY

echo "===== MODULE COHORT ====="

find "$O" -type f -name '*.ko' | wc -l |
    tee "$A/module-count.txt"

(
    cd "$O"
    find . -type f -name '*.ko' -print0 |
        sort -z |
        tar --null -T - --mtime=@0 --owner=0 --group=0 --numeric-owner -czf "$A/modules.tar.gz"
)

echo "===== QUALIFICATION STATUS ====="

cat > "$A/BUILD-STATUS.txt" <<STATUS
Kernel: $RELEASE
Compiler: GCC 15.2.0
Source baseline: E5 persistent94
Compilation: PASS
Configuration migration: REVIEW REQUIRED
Module ABI: REVIEW REQUIRED
Firmware assembly: NOT PERFORMED
Hardware qualification: NOT PERFORMED
Deployment authorised: NO
STATUS

cat "$A/BUILD-STATUS.txt"
