#!/bin/bash
set -euo pipefail
L=/work/recipe/src/platform/kernel/legacy-mc7510
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$L/tests/test_exports.py" > /work/export-tests.raw.txt 2>&1
python3 -I /work/recipe/src/platform/kernel/common/tools/canonicalize-test-receipt.py \
    --input /work/export-tests.raw.txt --output "$A/export-tests.txt" --policy "$A/export-test-policy.json"
python3 -I "$L/tools/inspect-reference.py" --module /work/reference/sc_mc7510_abi.private.ko --output "$A/exact-reference-module.json"
python3 -I "$L/tools/inspect-exports.py" --image /work/image/Image.private.bin \
    --module /work/reference/sc_mc7510_abi.private.ko --out "$A/retained-host-exports.json"
printf '%s\n' 'Exact retained Image, bounded native PREL32 tables, kallsyms and selected standard API/export witnesses only. No C-layout/CRC/loader compatibility, new module admission, replacement kernel or hardware action.' > "$A/BUILD-STATUS.txt"
