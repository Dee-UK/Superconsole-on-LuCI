#!/bin/bash
set -euo pipefail
# Independent development selection, using the common protected boot transport.
export SC_KERNEL_NATIVE_THERMAL_POLICY=1
export SC_KERNEL_FEATURE_PROFILE=/work/recipe/src/platform/kernel/common/features/profiles/e5-native-cooling-candidate.json
export SC_KERNEL_BOARD_POST_CONTRACT=/work/recipe/src/platform/kernel/mt6890/dts/e5-native-cooling-board.contract.json
bash /work/recipe/src/build-platform/recipes/mt6890-boot-control-e5.sh
