#!/bin/bash
set -euo pipefail
# Both generations use the sealed integrated.2 source as their input.
export SC_KERNEL_SOURCE_PROFILE=${SC_KERNEL_SOURCE_PROFILE:-integrated.2}
case "$SC_KERNEL_SOURCE_PROFILE" in
    integrated.2) release=6.18.44-sc-mt6990.6 ;;
    integrated.3) release=6.18.44-sc-mt6990.7 ;;
    *) exit 2 ;;
esac
bash /work/recipe/src/build-platform/recipes/mt6990-ppe-trial-kernel.sh
R=/work/recipe/src/platform/kernel
python3 -I "$R/mt6990/tests/test_integrated_compiler.py" > /work/integrated-compiler-tests.raw.txt 2>&1
python3 -I "$R/common/tools/canonicalize-test-receipt.py" --input /work/integrated-compiler-tests.raw.txt \
    --output "$SCBUILD_ARTIFACTS/integrated-compiler-tests.txt" --policy "$SCBUILD_ARTIFACTS/integrated-compiler-test-policy.json"
python3 -I "$R/mt6990/tools/check-integrated-compiler.py" --artifacts "$SCBUILD_ARTIFACTS" --release "$release"
printf '%s\n' "ER701 $SC_KERNEL_SOURCE_PROFILE software cohort, release $release. Existing cohorts unchanged. Board/boot/storage/recovery/runtime admission and hardware qualification remain separate." >> "$SCBUILD_ARTIFACTS/BUILD-STATUS.txt"
