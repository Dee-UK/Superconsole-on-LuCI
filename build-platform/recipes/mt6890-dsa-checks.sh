#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/mt6890
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$R/recipe/reconcile-mac-identity.py" --tree /work/source/linux --receipt "$A/mac-identity.json"
python3 -I "$R/recipe/reconcile-dsa.py" --tree /work/source/linux --receipt "$A/dsa-source.json"
python3 -I "$R/tests/check_dsa.py" --tree /work/source/linux > "$A/native-dsa-boundaries.txt"
python3 -I "$R/tests/check_dsa_vlan_reset.py" --tree /work/source/linux > "$A/native-dsa-vlan-reset.txt"
python3 -I "$R/tests/test_dsa_dt.py" > "$A/dsa-dt-negatives.txt" 2>&1
python3 -I "$R/tests/test_variant_config.py" > "$A/variant-config-tests.txt" 2>&1
printf '%s\n' 'B-KRN-08 stage 1 native DSA software boundaries pass; no hardware qualification or migration' > "$A/BUILD-STATUS.txt"
