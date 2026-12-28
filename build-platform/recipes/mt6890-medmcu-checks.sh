#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/mt6890
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$R/recipe/reconcile-medmcu-memory.py" --tree /work/source/linux --receipt "$A/medmcu-memory.json"
python3 -I "$R/tests/check_medmcu_memory.py" --tree /work/source/linux > "$A/medmcu-memory-boundaries.txt"
printf '%s\n' 'Native LK reserved-memory reader boundaries pass; no firmware operation or hardware qualification' > "$A/BUILD-STATUS.txt"
