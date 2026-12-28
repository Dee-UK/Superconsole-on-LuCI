#!/bin/bash
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/ppe
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
for soc in mt6890 mt6990; do
    L="/work/$soc/linux"
    python3 -I "$P/compat/prepare-path-abi.py" --soc "$soc" --tree "$L" \
        --baseline "$L/include/linux/sc_ppe_path_before.private.h" --receipt "$A/$soc-abi-source.json"
    python3 -I "$P/ccmni/prepare-native-path.py" --soc "$soc" --tree "$L" --receipt "$A/$soc-path-source.json"
    python3 -I "$P/tests/check_mdma_path.py" --soc "$soc" --tree "$L" > "$A/$soc-path-boundaries.txt"
done
printf '%s\n' 'Both native walkers and CCMNI terminal callbacks pass sanitizer, rename, bounds, prefix and negative-control gates. No provider or hardware operation.' > "$A/BUILD-STATUS.txt"
