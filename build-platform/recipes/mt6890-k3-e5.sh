#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/mt6890
mkdir -p "$SCBUILD_ARTIFACTS"
python3 -I "$R/recipe/repair-clock-debug.py" --tree /work/source/linux \
    --receipt "$SCBUILD_ARTIFACTS/clock-quality.json"
python3 -I "$R/tests/check_clock_debug.py" --tree /work/source/linux
python3 -I "$R/recipe/reconcile-power.py" --tree /work/source/linux \
    --receipt "$SCBUILD_ARTIFACTS/power-reconciliation.json"
python3 -I "$R/tests/check_power_boundaries.py" --tree /work/source/linux
bash /work/recipe/src/build-platform/recipes/mt6890-k2-e5.sh
printf '%s\n' 'K3: pinned power providers, E5 DVFSRC boundary and clock diagnostic corrections' \
    'Y5 composition, K4-K7 and hardware qualification remain open' >> "$SCBUILD_ARTIFACTS/BUILD-STATUS.txt"
