#!/bin/bash
set -euo pipefail
export SC_KERNEL_SOC=mt6890
exec bash /work/recipe/src/build-platform/recipes/kernel-ppe-flow-authority-compile.sh
