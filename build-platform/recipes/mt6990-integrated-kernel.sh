#!/bin/bash
set -euo pipefail
export SC_KERNEL_SOURCE_PROFILE=integrated.1
# Reuse the existing common compiler and native-PPE full-link/owner/startup gates.
bash /work/recipe/src/build-platform/recipes/mt6990-ppe-trial-kernel.sh
R=/work/recipe/src/platform/kernel
python3 -I "$R/mt6990/tests/test_integrated_compiler.py" > /work/integrated-compiler-tests.raw.txt 2>&1
python3 -I "$R/common/tools/canonicalize-test-receipt.py" --input /work/integrated-compiler-tests.raw.txt \
    --output "$SCBUILD_ARTIFACTS/integrated-compiler-tests.txt" --policy "$SCBUILD_ARTIFACTS/integrated-compiler-test-policy.json"
python3 -I "$R/mt6990/tools/check-integrated-compiler.py" --artifacts "$SCBUILD_ARTIFACTS"
printf '%s\n' 'Separately identified composed RTL8189ES/native PPE/native MMC software candidate; source, modules and kernel are one new exact cohort. Existing cohorts unchanged. Board/calibration/boot/storage/recovery/runtime and firmware admission remain separate.' >> "$SCBUILD_ARTIFACTS/BUILD-STATUS.txt"
