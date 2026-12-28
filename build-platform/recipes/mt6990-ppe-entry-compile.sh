#!/bin/bash
set -euo pipefail
export SC_KERNEL_SOC=mt6990 SC_KERNEL_PPE_ENTRY_LAYOUT=1
export SC_KERNEL_BASE_CONFIG=/work/config/kernel.config
exec bash /work/recipe/src/build-platform/recipes/kernel-ppe-mdma-tx-compile.sh
