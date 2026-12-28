#!/bin/bash
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/ppe
mkdir -p "$SCBUILD_ARTIFACTS"
python3 -I "$P/tests/check_med_owner.py" --soc "$SC_KERNEL_SOC" --reference /work/reference/linux > "$SCBUILD_ARTIFACTS/native-med-owner-checks.txt" 2>&1
python3 -I "$P/tests/check_endpoint_owner.py" > "$SCBUILD_ARTIFACTS/native-endpoint-owner-checks.txt" 2>&1
printf '%s\n' 'Actual owned MED/CCMNI helpers, pinned native host-info fields and primitive/MMIO lifetime models. No physical hardware qualification.' > "$SCBUILD_ARTIFACTS/BUILD-STATUS.txt"
