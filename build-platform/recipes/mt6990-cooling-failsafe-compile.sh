#!/bin/bash
set -euo pipefail
export SC_COOLING_REFERENCE_CONFIG=/work/config/kernel.config
export SC_COOLING_SOURCE_LOCK=/work/recipe/src/platform/kernel/common/cooling/failsafe/source-mt6990.lock.json
bash /work/recipe/src/build-platform/recipes/kernel-cooling-failsafe-compile.sh
