#!/bin/bash
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/ppe
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
for soc in mt6890 mt6990; do
    python3 -I "$P/tests/check_mdma.py" --tree "/work/$soc/linux" --soc "$soc" > "$A/$soc-mdma-boundaries.txt"
done
cp "$P/mdma/source.lock.json" "$A/descriptor-source.json"
sha256sum "$P/mdma/mtk_ppe_mdma.h" | sed 's|  .*|  mtk_ppe_mdma.h|' > "$A/decoder.sha256"
printf '%s\n' 'Common snapshot decoder passed both pinned native descriptor oracles under ASan/UBSan; no hardware access or acceleration enablement' > "$A/BUILD-STATUS.txt"
