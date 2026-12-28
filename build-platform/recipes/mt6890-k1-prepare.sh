#!/bin/bash
set -euo pipefail
umask 022
R=/work/recipe/src/platform/kernel/mt6890
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$R/recipe/prepare-k1.py" \
    --linux-archive /work/inputs/linux.tar.xz \
    --openwrt-tree /work/inputs/openwrt.tar.zst \
    --donor-files /work/donor --output /work/prepared
cp /work/prepared/receipt.json "$A/preparation.json"
cp /work/prepared/work/generic-patches.log "$A/generic-patches.log"
cp "$R/source.lock.json" "$A/source.lock.json"
cp "$R/generic-inputs.lock.json" "$A/generic-inputs.lock.json"
# Source-only output; no object files or private initramfs. This becomes a separate,
# immutable CAS input to the compiler job after successful archive verification.
tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner \
    --zstd -cf "$A/mt6890-k1-source.tar.zst" -C /work/prepared/work linux-6.12.112
printf '%s\n' 'Generic source and memory conversion: PASS' \
    'Kernel compilation: NOT PERFORMED' 'Hardware qualification: NOT PERFORMED' > "$A/BUILD-STATUS.txt"
