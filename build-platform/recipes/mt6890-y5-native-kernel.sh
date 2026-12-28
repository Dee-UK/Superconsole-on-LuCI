#!/bin/bash
set -euo pipefail
export SC_KERNEL_VARIANT=y5-210mu SC_KERNEL_SWITCHING_IMPL=none
export SC_KERNEL_NATIVE_DT_MACS=1 SC_KERNEL_TM1646=1
export SC_KERNEL_BOARD_CONTRACT=/work/recipe/src/platform/kernel/mt6890/dts/y5-native-board.contract.json
exec bash /work/recipe/src/build-platform/recipes/mt6890-variant-kernel.sh
