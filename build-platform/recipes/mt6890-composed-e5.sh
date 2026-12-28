#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/mt6890
mkdir -p "$SCBUILD_ARTIFACTS"
mv /work/source/linux-6.12.112 /work/source/linux
python3 -I "$R/recipe/compose-bsp.py" --tree /work/source/linux \
    --reference /work/reference/linux --receipt "$SCBUILD_ARTIFACTS/bsp-composition.json"
mkdir /work/source/reference
cp /work/reference/reference/kernel.config /work/reference/reference/Module.symvers /work/source/reference/
cp /work/reference/bootstrap94.private.cpio /work/source/
bash /work/recipe/src/build-platform/recipes/mt6890-k3-e5.sh
printf '%s\n' 'Source: verified generic baseline plus explicit hash-checked BSP overlay' \
    'K4-K7, Y5 composition and product firmware qualification remain open' >> "$SCBUILD_ARTIFACTS/BUILD-STATUS.txt"
