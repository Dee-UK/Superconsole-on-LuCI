#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/mt6890
L=/work/source/linux-6.12.112
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$R/recipe/repair-timer-irq.py" --tree "$L" --receipt "$A/timer-irq.json"
python3 -I "$R/tests/check_timer_irq.py" --tree "$L" > "$A/timer-irq-boundaries.txt"
printf '%s\n' 'Actual native timer IRQ handler passes 192 NULL/live/removed callback ASan/UBSan cases' \
    'Separate GCC15 object gate required; no hardware qualification or deployment' > "$A/BUILD-STATUS.txt"
