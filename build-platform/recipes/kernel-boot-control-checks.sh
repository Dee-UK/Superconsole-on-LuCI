#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/common/boot-control
python3 -I "$R/check.py" --out "$SCBUILD_ARTIFACTS/boot-control-planner.json" \
    > "$SCBUILD_ARTIFACTS/boot-control-tests.txt" 2>&1
python3 -I "$R/check-transaction.py" --out "$SCBUILD_ARTIFACTS/boot-control-transaction.json" \
    >> "$SCBUILD_ARTIFACTS/boot-control-tests.txt" 2>&1
cc --version > "$SCBUILD_ARTIFACTS/compiler.txt"
printf '%s\n' 'Common LK AB0 planner and transaction executor with synchronous memory backend/fault injection only. No native write transport, kernel/profile activation, device I/O or hardware qualification.' > "$SCBUILD_ARTIFACTS/BUILD-STATUS.txt"
