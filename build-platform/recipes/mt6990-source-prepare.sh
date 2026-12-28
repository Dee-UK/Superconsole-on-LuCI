#!/bin/bash
set -euo pipefail
A="$SCBUILD_ARTIFACTS"
P=/work/recipe/src/platform/kernel/mt6990
mkdir -p "$A"
python3 -I "$P/recipe/prepare-source.py" --upstream /work/inputs/linux.tar.xz --reference /work/inputs/reference.tar.gz \
    --tree /work/source/linux --overlay /work/reference-overlay --receipt "$A/source-composition.json"
python3 -I /work/recipe/src/platform/kernel/common/source/tests/test_compose.py > "$A/composer-tests.txt" 2>&1
python3 -I /work/recipe/src/platform/kernel/common/source/tests/test_extract.py > "$A/extractor-tests.txt" 2>&1
python3 -I /work/recipe/src/platform/kernel/mt6890/tests/test_bsp_composition.py > "$A/mt6890-regression-tests.txt" 2>&1
tar --format=gnu --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner \
    -C /work/source -cf - linux | zstd -T1 -9 -o "$A/mt6990-common-source.tar.zst"
sha256sum "$A/mt6990-common-source.tar.zst" > "$A/source-archive.sha256"
printf '%s\n' 'Common source preparation only: complete inventory checked, explicit residual deltas and exclusions. No compilation, firmware, board or hardware qualification.' > "$A/BUILD-STATUS.txt"
