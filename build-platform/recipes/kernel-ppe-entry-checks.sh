#!/bin/bash
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/ppe
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$P/tests/check_mdma_entry.py" --reference /work/reference/mt6990-hwnat/src > "$A/entry-placement-sanitizers.txt"
python3 -I "$P/tests/check_mdma_tx.py" --reference /work/reference/mt6990-hwnat/src > "$A/destination-source-oracle.txt"
cp "$P/mdma/entry-layout.lock.json" "$A/entry-layout.lock.json"
printf '%s\n' 'Actual source entry layout and separately source-qualified scalars pass sanitizer placement/bounds/state/unchanged-error gates. No live table, provider or hardware.' > "$A/BUILD-STATUS.txt"
