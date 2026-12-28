#!/bin/bash
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/ppe
mkdir -p "$SCBUILD_ARTIFACTS"
python3 -I "$P/tests/check_flow_rule.py" --soc "$SC_KERNEL_SOC" --reference /work/reference/linux > "$SCBUILD_ARTIFACTS/native-flow-rule-checks.txt" 2>&1
python3 -I "$P/tests/check_native_ft.py" --soc "$SC_KERNEL_SOC" --reference /work/reference/linux > "$SCBUILD_ARTIFACTS/native-ft-frontend-checks.txt" 2>&1
printf '%s\n' 'Actual pinned native nftables action constructors and owned request parser; no flow callback registration or hardware operation.' > "$SCBUILD_ARTIFACTS/BUILD-STATUS.txt"

python3 -I "$P/tests/check_native_flow.py" --soc "$SC_KERNEL_SOC" --reference /work/reference/linux > "$SCBUILD_ARTIFACTS/native-flow-engine-checks.txt" 2>&1
python3 -I "$P/tests/check_med_owner.py" --soc "$SC_KERNEL_SOC" --reference /work/reference/linux > "$SCBUILD_ARTIFACTS/native-med-owner-checks.txt" 2>&1
