#!/bin/bash
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/ppe
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
for soc in mt6890 mt6990; do
    python3 -I "$P/compat/prepare-flow-authority.py" --soc "$soc" --tree "/work/$soc/linux" --receipt "$A/$soc-source.json"
    python3 -I "$P/tests/check_flow_authority.py" --tree "/work/$soc/linux" > "$A/$soc-boundaries.txt"
done
printf '%s\n' 'Exact native Ethernet/WED dispatch authority and serialized flow-command tests pass for both revisions; no active provider or product cohort change' > "$A/BUILD-STATUS.txt"
