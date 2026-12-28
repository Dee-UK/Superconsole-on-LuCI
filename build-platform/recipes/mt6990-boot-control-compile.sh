#!/bin/bash
set -euo pipefail
export SC_BOOT_CONTROL_REFERENCE_CONFIG=/work/config/kernel.config
bash /work/recipe/src/build-platform/recipes/kernel-boot-control-compile.sh
