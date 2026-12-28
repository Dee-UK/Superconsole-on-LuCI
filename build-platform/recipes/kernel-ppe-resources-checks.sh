#!/bin/bash
set -euo pipefail
mkdir -p "$SCBUILD_ARTIFACTS"
python3 -I /work/recipe/src/platform/kernel/common/ppe/tests/check_resources.py > "$SCBUILD_ARTIFACTS/resource-lifecycle.txt"
printf '%s\n' 'Actual common resource manager with native Debian ASan/UBSan primitive models and pthread drain interleavings. No live provider or hardware.' > "$SCBUILD_ARTIFACTS/BUILD-STATUS.txt"
