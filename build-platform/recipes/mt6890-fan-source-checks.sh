#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/mt6890
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$R/tools/derive-stock-fan-binding.py" --evidence /work/evidence --output "$A/fan-source-binding.json"
cmp "$A/fan-source-binding.json" /work/recipe/src/qualification/kernel/evidence/e5-fan-source-binding-20261127.json
cp "$R/fan-source.lock.json" "$A/fan-source-inputs.json"
printf '%s\n' 'Exact stock source/DT/module allocation derives controller line9 active-high from legacy GPIO277; no hardware access or actuation' > "$A/BUILD-STATUS.txt"
