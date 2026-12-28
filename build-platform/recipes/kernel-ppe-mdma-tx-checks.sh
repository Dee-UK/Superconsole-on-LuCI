#!/bin/bash
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/ppe
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$P/tests/check_mdma_tx.py" --reference /work/reference/mt6990-hwnat/src > "$A/destination-source-oracle.txt"
python3 -I "$P/tests/check_mdma_tx.py" > "$A/destination-public-vectors.txt"
cp "$P/mdma/tx-format.lock.json" "$A/format-source-lock.json"
printf '%s\n' 'Actual preserved source destination functions/declarations and public derivative vectors pass sanitizers and regression controls; no complete FOE placement or hardware claim.' > "$A/BUILD-STATUS.txt"
