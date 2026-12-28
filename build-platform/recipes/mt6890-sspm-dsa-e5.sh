#!/bin/bash
set -euo pipefail
# Independent DSA continuation; preserve the immutable swconfig Alpha.2 target.
export SC_KERNEL_SWITCHING_IMPL=dsa-mt7530
exec bash /work/correction/src/build-platform/recipes/mt6890-sspm-alpha-e5.sh
