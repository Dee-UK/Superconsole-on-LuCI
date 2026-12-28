#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/legacy-mc7510/nft
A="$SCBUILD_ARTIFACTS"
# A device build kind may select the existing compiler's bridge candidate.
# Keep the default retained core/set build unchanged.
bridge=()
case "${SC_LEGACY_NFT_BRIDGE:-0}" in
    0) ;;
    1) bridge=(--bridge) ;;
    *) echo 'SC_LEGACY_NFT_BRIDGE must be 0 or 1' >&2; exit 2 ;;
esac
python3 -I "$R/compile-core-lifetime.py" --source /work/upstream/linux-5.4.238 \
    --reference /work/reference --image /work/image/Image.private.bin \
    --providers /work/stock-providers --patches /work/patches \
    --report fib-legacy-nft-firewall-compiler.json --config firewall-reference.config \
    --jobs "$SCBUILD_JOBS" --out /work/core-lifetime "${bridge[@]}"
for f in /work/core-lifetime/*; do
    if [ -f "$f" ]; then cp "$f" "$A/"; fi
done
printf '%s\n' 'Native core/set source modules with deferred destruction completed before unload. Existing configuration and source composition; no full firewall rebuild, replacement Image, target load or fw4/hardware admission.' > "$A/BUILD-STATUS.txt"
