#!/bin/bash
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/ppe
A="$SCBUILD_ARTIFACTS"
export UBSAN_OPTIONS=halt_on_error=1 ASAN_OPTIONS=detect_leaks=0:abort_on_error=1
python3 -I "$P/tests/check_native_eth.py" --native-header /work/reference/linux/drivers/misc/mediatek/ethernet/mtk_eth_soc.h > "$A/native-ethernet-adapter-tests.txt" 2>&1
python3 -I "$P/tests/check_native_eth_owner.py" > "$A/native-ethernet-manager-tests.txt" 2>&1
python3 -I "$P/tests/check_native_flow.py" --reference /work/reference/linux > "$A/native-flow-status-tests.txt" 2>&1
python3 -I "$P/tests/check_native_ft.py" --reference /work/reference/linux --soc mt6890 > "$A/native-ft-status-tests.txt" 2>&1
python3 -I "$P/tests/check_resources.py" > "$A/native-resource-tests.txt" 2>&1
printf '%s\n' 'Actual owned host/flow/frontend/resource routines with explicit hardware and kernel boundary models. No physical hardware qualification or deployment.' > "$A/BUILD-STATUS.txt"
