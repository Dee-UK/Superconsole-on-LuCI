#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$R/legacy-mc7510/tests/test_nft_sets.py" > /work/set-tests.raw.txt 2>&1
python3 -I "$R/common/tools/canonicalize-test-receipt.py" --input /work/set-tests.raw.txt \
    --output "$A/set-tests.txt" --policy "$A/set-test-policy.json"
python3 -I "$R/legacy-mc7510/nft/compile-reference.py" --source /work/upstream/linux-5.4.238 \
    --image /work/image/Image.private.bin --provider /work/provider/nfnetlink.private.ko \
    --jobs "$SCBUILD_JOBS" --out /work/native-reference
python3 -I "$R/legacy-mc7510/nft/compile-sets.py" --source /work/upstream/linux-5.4.238 \
    --image /work/image/Image.private.bin --provider /work/provider/nfnetlink.private.ko \
    --core-reference /work/native-reference/legacy-nft-source-compiler.json \
    --patches /work/patches --jobs "$SCBUILD_JOBS" --out /work/set-reference
python3 -I "$R/legacy-mc7510/nft/check-set-lifecycle.py" \
    --source /work/upstream/linux-5.4.238/net/netfilter/nft_set_pipapo.c \
    --no-sanitize --out "$A/set-lifecycle-regression.json" > "$A/set-lifecycle-regression.txt" 2>&1
cp /work/native-reference/{namespace-source.json,legacy-nft-source-compiler.json,native-reference.config,nf_tables.reference.o,core-compile.log,prepare.log} "$A/"
cp /work/set-reference/{set-source.json,legacy-nft-set-compiler.json,set-reference.config} "$A/"
cp /work/set-reference/*.log /work/set-reference/*.o "$A/"
printf '%s\n' 'Module-only source/ABI compiler reference for bounded concatenated interval sets and allocation-free finalization source. No replacement Image, module envelope/load, full fw4/NAT or hardware admission.' > "$A/BUILD-STATUS.txt"
