#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel
A="$SCBUILD_ARTIFACTS"
bash /work/recipe/src/build-platform/recipes/legacy-nft-route-compile.sh
python3 -I "$R/legacy-mc7510/nft/compile-firewall.py" --source /work/upstream/linux-5.4.238 \
    --image /work/image/Image.private.bin --providers /work/stock-providers \
    --route-reference "$A/legacy-nft-route-compiler.json" --jobs "$SCBUILD_JOBS" --out /work/firewall-reference
cp /work/firewall-reference/{legacy-nft-firewall-compiler.json,stock-provider-reference.json,nat-bridge-regression.json,firewall-reference.config} "$A/"
for f in /work/firewall-reference/*.log /work/firewall-reference/*.o; do
    cp "$f" "$A/firewall-$(basename "$f")"
done
printf '%s\n' 'Twenty-object stock-kernel nft firewall/NAT source and typed-header compiler reference only. Exact original stock dependencies kept. No manually constructed module metadata, replacement Image, target load, full fw4 or hardware admission.' > "$A/BUILD-STATUS.txt"
