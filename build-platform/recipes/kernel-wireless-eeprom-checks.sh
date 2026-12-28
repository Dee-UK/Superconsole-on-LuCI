#!/bin/bash
set -euo pipefail
W=/work/recipe/src/platform/kernel/common/wireless
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
for soc in mt6890 mt6990; do
    python3 -I "$W/prepare-eeprom.py" --soc "$soc" --tree "/work/$soc/linux" --receipt "$A/$soc-source.json"
    python3 -I "$W/tests/check_eeprom.py" --tree "/work/$soc/linux" > "$A/$soc-boundaries.txt"
done
cp "$W/source.lock.json" "$A/wireless-inputs.json"
printf '%s\n' 'Both exact native wireless source revisions pass firmware/calibration boundary sanitizers; no device access' > "$A/BUILD-STATUS.txt"
