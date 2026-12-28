#!/bin/bash
set -euo pipefail
# One declarative development selection; all implementations remain common.
R=/work/recipe/src/platform/kernel
export SC_KERNEL_NATIVE_PPE=1
export SC_KERNEL_NATIVE_THERMAL_POLICY=1
export SC_KERNEL_SWITCHING_IMPL=dsa-mt7530
export SC_KERNEL_FEATURE_PROFILE="$R/common/features/profiles/e5-combined-candidate.json"
export SC_KERNEL_BOARD_POST_CONTRACT="$R/mt6890/dts/e5-combined-board.contract.json"
bash /work/recipe/src/build-platform/recipes/mt6890-boot-control-e5.sh
python3 -I "$R/common/ppe/host/check-linked.py" --output /work/output --artifacts "$SCBUILD_ARTIFACTS"
