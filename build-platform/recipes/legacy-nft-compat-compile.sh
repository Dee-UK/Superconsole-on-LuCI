#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel
N="$R/legacy-mc7510/nft"
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
for kind in device sets; do
    python3 -I "$R/legacy-mc7510/tests/test_nft_$kind.py" > "/work/$kind-tests.raw.txt" 2>&1
    python3 -I "$R/common/tools/canonicalize-test-receipt.py" --input "/work/$kind-tests.raw.txt" \
        --output "$A/$kind-tests.txt" --policy "$A/$kind-test-policy.json"
done
python3 -I "$N/compile-reference.py" --source /work/upstream/linux-5.4.238 \
    --image /work/image/Image.private.bin --provider /work/provider/nfnetlink.private.ko \
    --jobs "$SCBUILD_JOBS" --out /work/native-reference
python3 -I "$N/compile-sets.py" --source /work/upstream/linux-5.4.238 \
    --image /work/image/Image.private.bin --provider /work/provider/nfnetlink.private.ko \
    --core-reference /work/native-reference/legacy-nft-source-compiler.json \
    --patches /work/patches --jobs "$SCBUILD_JOBS" --out /work/set-reference
python3 -I "$N/compile-device.py" --source /work/upstream/linux-5.4.238 \
    --image /work/image/Image.private.bin --provider /work/provider/nfnetlink.private.ko \
    --core-reference /work/native-reference/legacy-nft-source-compiler.json \
    --source-lock "$N/device-after-sets.lock.json" --with-sets \
    --jobs "$SCBUILD_JOBS" --out /work/device-reference
python3 -I "$N/check-set-lifecycle.py" --source /work/upstream/linux-5.4.238/net/netfilter/nft_set_pipapo.c \
    --no-sanitize --out "$A/set-lifecycle-regression.json" > "$A/set-lifecycle-regression.txt" 2>&1
cp /work/native-reference/{namespace-source.json,legacy-nft-source-compiler.json,native-reference.config,nf_tables.reference.o,core-compile.log,prepare.log} "$A/"
cp /work/set-reference/{set-source.json,legacy-nft-set-compiler.json,set-reference.config} "$A/"
cp /work/device-reference/{device-source.json,legacy-nft-device-compiler.json} "$A/"
for phase in set device; do
    for f in /work/$phase-reference/*.log /work/$phase-reference/*.o; do
        cp "$f" "$A/$phase-$(basename "$f")"
    done
done
python3 -I "$N/check-composed.py" --artifacts "$A" --out "$A/legacy-nft-composed-source.json"
printf '%s\n' 'Composed stock-kernel nft source/compiler reference only: private namespace, bounded sets and explicit type/owner views. No replacement Image, module envelope/load, full packet/NAT/fw4 or hardware admission.' > "$A/BUILD-STATUS.txt"
