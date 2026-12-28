#!/bin/bash
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/motor/gpio-phase-stepper
python3 -I "$P/tests/check_sequence.py" > "$SCBUILD_ARTIFACTS/sequence-checks.txt" 2>&1
printf '%s\n' 'Actual common-C sanitizer checks only; no motor or device access.' > "$SCBUILD_ARTIFACTS/BUILD-STATUS.txt"
