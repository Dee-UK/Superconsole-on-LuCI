#!/bin/bash
set -euo pipefail
C=/work/recipe/src/platform/kernel/common/power/scpsys
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$C/check.py" --reference /work/reference/linux/drivers/pmdomain/mediatek/mtk-scpsys.c \
    --out "$A/scpsys-result.json" > "$A/scpsys-checks.txt" 2>&1
cc --version > "$A/compiler.txt"
printf '%s\n' 'Unchanged actual scpsys predicates/power-on routine with explicit MMIO/poll/clock/regulator/SRAM/bus boundary models.' \
    'ASan/UBSan/error propagation and mutation controls only. No native Kbuild, kernel payload change, power-domain experiment or hardware operation.' > "$A/BUILD-STATUS.txt"
