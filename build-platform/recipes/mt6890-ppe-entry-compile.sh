#!/bin/bash
set -euo pipefail
export SC_KERNEL_SOC=mt6890 SC_KERNEL_PPE_ENTRY_LAYOUT=1
exec bash /work/recipe/src/build-platform/recipes/kernel-ppe-mdma-tx-compile.sh
