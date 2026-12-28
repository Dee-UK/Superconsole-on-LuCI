#!/bin/bash
set -euo pipefail
export SC_KERNEL_VARIANT=y5-210mu
export SC_KERNEL_SWITCHING_IMPL=none
exec bash /work/recipe/src/build-platform/recipes/mt6890-variant-kernel.sh
