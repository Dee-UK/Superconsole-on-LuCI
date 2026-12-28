#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/legacy-mc7510/nft/packet
bash /work/recipe/src/build-platform/recipes/legacy-nft-firewall-compile.sh
python3 -I "$R/compile.py" --image /work/image/Image.private.bin --stock /work/stock-witnesses \
    --source /work/upstream/linux-5.4.238 --out /work/shared-fields
cp /work/shared-fields/{fixture.elf,legacy-shared-fields-compiler.json,shared-reference.o} "$SCBUILD_ARTIFACTS/"
cp /work/shared-fields/fixture-compile.log "$SCBUILD_ARTIFACTS/shared-fixture-compile.log"
cp /work/shared-fields/header-probe.log "$SCBUILD_ARTIFACTS/shared-header-probe.log"
printf '%s\n' 'Complete twenty-object source reference plus bounded retained-instruction witness and current5.4 typed headers. Fixture compiled but not executed here. No replacement Image, module entry or target load; full fw4/hardware admission remains closed.' > "$SCBUILD_ARTIFACTS/BUILD-STATUS.txt"
