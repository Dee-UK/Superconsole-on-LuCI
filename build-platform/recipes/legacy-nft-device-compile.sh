#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$R/legacy-mc7510/tests/test_nft_device.py" > /work/device-tests.raw.txt 2>&1
python3 -I "$R/common/tools/canonicalize-test-receipt.py" --input /work/device-tests.raw.txt \
    --output "$A/device-tests.txt" --policy "$A/device-test-policy.json"
python3 -I "$R/legacy-mc7510/nft/compile-reference.py" --source /work/upstream/linux-5.4.238 \
    --image /work/image/Image.private.bin --provider /work/provider/nfnetlink.private.ko \
    --jobs "$SCBUILD_JOBS" --out /work/native-reference
python3 -I "$R/legacy-mc7510/nft/compile-device.py" --source /work/upstream/linux-5.4.238 \
    --image /work/image/Image.private.bin --provider /work/provider/nfnetlink.private.ko \
    --core-reference /work/native-reference/legacy-nft-source-compiler.json \
    --jobs "$SCBUILD_JOBS" --out /work/device-reference
cp /work/native-reference/{namespace-source.json,legacy-nft-source-compiler.json,native-reference.config,nf_tables.reference.o,core-compile.log,prepare.log} "$A/"
cp /work/device-reference/{device-source.json,legacy-nft-device-compiler.json} "$A/"
cp /work/device-reference/*-consumers.log /work/device-reference/*-probe.log /work/device-reference/*.o "$A/"
cp /work/device-reference/*-aggregate.log "$A/"
printf '%s\n' 'Stock-kernel module-only source reference: five nft consumers through explicit device type/namespace owner profiles. No replacement Image, module envelope/load, complete packet ABI, NAT/fw4 admission or hardware operation.' > "$A/BUILD-STATUS.txt"
