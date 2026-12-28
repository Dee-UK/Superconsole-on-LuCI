#!/bin/bash
# ER701 board stage: reuse the exact integrated.2 linked kernel and modules; only the
# declarative board DT changes (stock DT + reviewed contract), framed as the single-entry
# MediaTek DT table the stock LK boots (qualification/kernel/ER701-ROOT-HANDOFF.md).
# No compiler, no driver change, no firmware, no device access.
set -euo pipefail
C=/work/recipe/src/platform/kernel/common
B=/work/baseline/cohort
A="$SCBUILD_ARTIFACTS"
python3 -I "$C/tools/verify-artifacts.py" "$SC_KERNEL_BASE_MANIFEST" "$B" > "$A/baseline-admission.json"
# Private stock boot_a DT (nsmith1979's unit, er701-boot-dt-extraction-20261203.json): exact hash only.
S=/work/private/stock-boot_a.dtb
test "$(sha256sum "$S" | cut -d' ' -f1)" = 7263eef8c798833c2083dab1a06f7c78b8ef059b845af7f8f6f44d6ebe7541b2
test "$(sha256sum "$SC_KERNEL_BOARD_CONTRACT" | cut -d' ' -f1)" = "$SC_KERNEL_BOARD_CONTRACT_SHA256"
python3 -I "$C/tools/prepare-board-dt.py" --board "$S" --contract "$SC_KERNEL_BOARD_CONTRACT" \
    --dtc /work/native/dtc --output /work/board > "$A/board-dt-summary.json"
cp /work/board/kernel-native-board.dtb "$A/kernel-native-board.dtb"
cp /work/board/native-board-dt.json "$A/board-dt.json"
python3 -I "$C/tools/dt-table.py" --dtb "$A/kernel-native-board.dtb" --output "$A/kernel-native-board.dtimg" \
    --receipt "$A/board-dt-framing.json"
# Carry the reused kernel and modules unchanged so the stage output is one complete cohort.
for f in "$B"/*; do
    n=${f##*/}
    case "$n" in kernel-native-board.dtb|kernel-native-board.dtimg) continue ;; esac
    cp -a "$f" "$A/$n"
done
cp /work/native/provenance.json "$A/native-tool-provenance.json"
printf '%s\n' 'ER701 board stage: exact integrated.2 Image.gz/modules reused; stock DT plus reviewed board contract, DT table framed.' \
    'No compiler, driver, firmware or device change. Firmware admission, boot trial and recovery qualification remain separate.' > "$A/BOARD-STAGE-STATUS.txt"
