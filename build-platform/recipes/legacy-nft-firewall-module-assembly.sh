#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/legacy-mc7510
A="$SCBUILD_ARTIFACTS"
python3 -I "$R/nft/link-reference-modules.py" \
    --source /work/upstream/linux-5.4.238 --reference /work/reference \
    --image /work/image/Image.private.bin --providers /work/stock-providers \
    --report fib-legacy-nft-firewall-compiler.json --config firewall-reference.config \
    --profile retained --object-prefix fib-retained- --all-modules \
    --provider-reference /work/core --provider-report core-lifetime.json \
    --provider-module nf_tables --provider-module nf_tables_set \
    --jobs "$SCBUILD_JOBS" --out /work/module-assembly
cp /work/module-assembly/{module-assembly.json,prepare.log,modules.log} "$A/"
cp /work/module-assembly/modules/{*.ko,*.mod.c,*.mod.o,Module.symvers} "$A/"
printf '%s\n' 'Standard Kbuild assembly of remaining manifest-selected firewall/NAT objects, reusing corrected core/set providers from the same source/configuration. No packet-source recompilation, replacement Image, target load or full-fw4 admission.' > "$A/BUILD-STATUS.txt"
