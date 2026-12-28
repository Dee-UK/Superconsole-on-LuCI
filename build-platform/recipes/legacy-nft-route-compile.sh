#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel
A="$SCBUILD_ARTIFACTS"
# Same declared composition; add routing under one final matching configuration.
bash /work/recipe/src/build-platform/recipes/legacy-nft-compat-compile.sh
python3 -I "$R/legacy-mc7510/tests/test_nft_route.py" > /work/route-tests.raw.txt 2>&1
python3 -I "$R/common/tools/canonicalize-test-receipt.py" --input /work/route-tests.raw.txt \
    --output "$A/route-tests.txt" --policy "$A/route-test-policy.json"
python3 -I "$R/legacy-mc7510/nft/compile-route.py" --source /work/upstream/linux-5.4.238 \
    --image /work/image/Image.private.bin --provider /work/provider/nfnetlink.private.ko \
    --composed "$A/legacy-nft-composed-source.json" --jobs "$SCBUILD_JOBS" --out /work/route-reference
cp /work/route-reference/{route-source.json,legacy-nft-route-compiler.json,route-reference.config} "$A/"
for f in /work/route-reference/*.log /work/route-reference/*.o; do
    cp "$f" "$A/route-$(basename "$f")"
done
printf '%s\n' 'Stock-kernel nft route expression source/compiler reference after composed set/type-owner stages. Explicit IPv4 exported NOREF boundary; IPv6 and packet ABI remain unqualified. No Image, module envelope/load, fw4 or hardware admission.' > "$A/BUILD-STATUS.txt"
