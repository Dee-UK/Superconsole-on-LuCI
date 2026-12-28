#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/legacy-mc7510
A="$SCBUILD_ARTIFACTS"
python3 -I "$R/nft/link-reference-modules.py" \
    --source /work/upstream/linux-5.4.238 --reference /work/reference \
    --image /work/image/Image.private.bin --providers /work/stock-providers \
    --report fib-legacy-nft-firewall-compiler.json --config firewall-reference.config \
    --profile retained --object-prefix fib-retained- \
    --module nf_tables --module nf_tables_set --jobs "$SCBUILD_JOBS" --out /work/module-assembly
cp /work/module-assembly/{module-assembly.json,prepare.log,modules.log} "$A/"
cp /work/module-assembly/modules/{*.ko,*.mod.c,*.mod.o,Module.symvers} "$A/"
printf '%s\n' 'Native standard Kbuild module assembly using unchanged qualified retained-profile core/set objects. No new packet-source compilation, Image, target load, whole loader/registration ABI, fw4 admission or hardware operation.' > "$A/BUILD-STATUS.txt"
