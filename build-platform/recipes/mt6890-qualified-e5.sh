#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/mt6890
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
mv /work/source/linux-6.12.112 /work/source/linux
python3 -I "$R/recipe/compose-bsp.py" --tree /work/source/linux \
    --reference /work/reference/linux --receipt "$A/bsp-composition.json"
mkdir /work/source/reference
cp /work/reference/reference/kernel.config /work/reference/reference/Module.symvers /work/source/reference/
cp /work/reference/bootstrap94.private.cpio /work/source/
python3 -I "$R/recipe/prepare-reference.py" --tree /work/source/linux --donor /work/donor --receipts "$A"
bash /work/compiler/e5-kernel.sh
python3 -I "$R/tools/variant-config.py" e5-250ma --check /work/output/.config > "$A/variant-config-check.txt"
python3 -I /work/recipe/src/platform/kernel/common/tools/verify-cohort.py \
    --symvers /work/output/Module.symvers --modules /work/output --kernel-release 6.12.112 \
    --output "$A/module-cohort.json"
cp /work/output/modules.builtin /work/output/modules.builtin.modinfo /work/output/modules.order "$A/"
printf '%s\n' 'Common source composition, quality changes and native module gate: PASS' \
    'Reference configuration and diagnostic bootstrap retained: not product firmware' \
    'Y5 and full K2-K7 integration, APK assembly and hardware qualification remain open' >> "$A/BUILD-STATUS.txt"
