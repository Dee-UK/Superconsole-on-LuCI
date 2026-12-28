#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/legacy-mc7510
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$R/tools/inspect-reference.py" --module /work/reference/sc_mc7510_abi.private.ko --output "$A/legacy-reference.json"
python3 -I "$R/tests/test_reference.py" > "$A/reference-tests.txt" 2>&1
cp "$R/reference.lock.json" "$A/legacy-contract.json"
printf '%s\n' 'Exact retained MC7510 scalar/logging reference inspected; no kernel compilation, module admission, live load or hardware change' > "$A/BUILD-STATUS.txt"
