#!/bin/bash
set -euo pipefail
export SC_KERNEL_SWITCHING_IMPL=dsa-mt7530
exec bash /work/recipe/src/build-platform/recipes/mt6890-fan-e5.sh
