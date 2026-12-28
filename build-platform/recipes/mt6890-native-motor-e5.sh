#!/bin/bash
set -euo pipefail
# Opt-in bench cohort; no motion on probe and no automatic alignment owner.
R=/work/recipe/src/platform/kernel
# Fail before compilation if the immutable tools input omits allocation proof.
cmp /work/fan-proof/fan-source-binding.json \
    /work/recipe/src/qualification/kernel/evidence/e5-fan-source-binding-20261127.json
export SC_KERNEL_GPIO_PHASE_STEPPER=1
export SC_KERNEL_FEATURE_PROFILE="$R/common/features/profiles/e5-motor-candidate.json"
export SC_KERNEL_BOARD_POST_CONTRACT="$R/mt6890/dts/e5-native-motor-board.contract.json"
bash /work/recipe/src/build-platform/recipes/mt6890-native-rgb-e5.sh
A="$SCBUILD_ARTIFACTS"
grep -qx CONFIG_GPIO_PHASE_STEPPER=y "$A/kernel.config"
python3 -I "$R/mt6890/tests/check_motor_board.py" --artifacts "$A" > "$A/motor-board-checks.txt" 2>&1
# Preserve unique linked diagnosis inputs rather than pinning a complete tree.
gzip -9n -c /work/output/vmlinux > "$A/vmlinux.gz"
printf '%s\n' 'Motor bench cohort: builtin driver, all-off probe, relative steps only.' \
  'Board request limits are provisional, not qualified mechanical travel.' \
  'No firmware deployment, GPIO claim or motor movement authorised by compilation.' >> "$A/BUILD-STATUS.txt"
