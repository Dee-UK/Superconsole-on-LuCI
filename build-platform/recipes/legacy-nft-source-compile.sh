#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$R/legacy-mc7510/tests/test_nft_namespace.py" > /work/namespace-tests.raw.txt 2>&1
python3 -I "$R/legacy-mc7510/tests/test_nft_source_compile.py" > /work/source-parser-tests.raw.txt 2>&1
for kind in namespace source-parser; do
    python3 -I "$R/common/tools/canonicalize-test-receipt.py" --input "/work/$kind-tests.raw.txt" \
        --output "$A/$kind-tests.txt" --policy "$A/$kind-test-policy.json"
done
python3 -I "$R/legacy-mc7510/nft/compile-reference.py" --source /work/upstream/linux-5.4.238 \
    --image /work/image/Image.private.bin --provider /work/provider/nfnetlink.private.ko \
    --jobs "$SCBUILD_JOBS" --out /work/native-reference
cp /work/native-reference/{namespace-source.json,legacy-nft-source-compiler.json,native-reference.config,nf_tables.reference.o,core-compile.log,prepare.log} "$A/"
printf '%s\n' 'Reconstructed upstream 5.4 nftables module-object source and explicit private namespace ABI probes only. No replacement Image, complete vendor headers, module envelope/load, packet/NAT/fw4 admission or hardware operation.' > "$A/BUILD-STATUS.txt"
