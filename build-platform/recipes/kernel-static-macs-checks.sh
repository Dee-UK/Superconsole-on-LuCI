#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/mt6890
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$R/tests/check_static_macs.py" --owned > "$A/static-mac-sanitizers.txt"
cp "$R/recipe/reconcile-static-macs.py" "$A/owned-topology-transform.py"
printf '%s\n' 'Actual owned native MAC helper passes ASan/UBSan and hardcoded-address regression control; materialization/native compiler gate is separate. No hardware.' > "$A/BUILD-STATUS.txt"
