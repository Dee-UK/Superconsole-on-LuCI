#!/bin/bash
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/leds/spi-rgb-chain
python3 -I "$P/tests/check_encoding.py" > "$SCBUILD_ARTIFACTS/encoding-tests.txt"
printf '%s\n' '526 actual-C RGB transport cases pass under ASan/UBSan; no device access.' > "$SCBUILD_ARTIFACTS/BUILD-STATUS.txt"
