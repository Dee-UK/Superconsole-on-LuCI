#!/bin/bash
set -euo pipefail
export SC_KERNEL_VARIANT=e5-250ma
exec bash /work/recipe/src/build-platform/recipes/mt6890-variant-kernel.sh
