#!/bin/bash
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/ppe
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$P/tests/check_resources.py" > "$A/resource-checks.txt" 2>&1
python3 -I "$P/tests/check_ipv4_source.py" --reference /work/reference/mt6990-hwnat/src > "$A/ipv4-checks.txt" 2>&1
python3 -I "$P/tests/check_native_hw.py" > "$A/hardware-model-checks.txt" 2>&1
cc --version > "$A/compiler.txt"
printf '%s\n' 'Actual common resource/IPv4 source-oracle sanitizer qualification; no active provider or hardware operation.' > "$A/BUILD-STATUS.txt"
