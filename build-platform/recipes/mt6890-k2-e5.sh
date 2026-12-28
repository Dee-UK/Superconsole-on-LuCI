#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/mt6890
mkdir -p "$SCBUILD_ARTIFACTS"
python3 -I "$R/recipe/reconcile-modem.py" --tree /work/source/linux \
    --receipt "$SCBUILD_ARTIFACTS/modem-reconciliation.json"
python3 -I "$R/tests/check_modem_boundaries.py" --tree /work/source/linux
bash /work/recipe/src/build-platform/recipes/mt6890-k1-e5.sh
printf '%s\n' 'K2: pinned modem source reconciliation and E5 remap boundary' \
    'Y5 composition, K3-K7 and hardware qualification remain open' >> "$SCBUILD_ARTIFACTS/BUILD-STATUS.txt"
