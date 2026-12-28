#!/bin/bash
set -euo pipefail
# Independent native RGB selection; reuse the accepted combined implementation.
R=/work/recipe/src/platform/kernel
export SC_KERNEL_NATIVE_PPE=1
export SC_KERNEL_NATIVE_THERMAL_POLICY=1
export SC_KERNEL_SWITCHING_IMPL=dsa-mt7530
export SC_KERNEL_SPI_RGB_CHAIN=1
export SC_KERNEL_FEATURE_PROFILE="${SC_KERNEL_FEATURE_PROFILE:-$R/common/features/profiles/e5-rgb-candidate.json}"
export SC_KERNEL_BOARD_POST_CONTRACT="${SC_KERNEL_BOARD_POST_CONTRACT:-$R/mt6890/dts/e5-native-rgb-board.contract.json}"
bash /work/recipe/src/build-platform/recipes/mt6890-boot-control-e5.sh
python3 -I "$R/common/ppe/host/check-linked.py" --output /work/output --artifacts "$SCBUILD_ARTIFACTS"
grep -qx CONFIG_LEDS_CLASS_MULTICOLOR=y "$SCBUILD_ARTIFACTS/kernel.config"
grep -qx CONFIG_LEDS_SPI_RGB_CHAIN=y "$SCBUILD_ARTIFACTS/kernel.config"
