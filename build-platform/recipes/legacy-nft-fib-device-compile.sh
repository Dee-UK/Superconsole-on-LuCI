#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/legacy-mc7510/nft/packet
A="$SCBUILD_ARTIFACTS"
bash /work/recipe/src/build-platform/recipes/legacy-nft-firewall-compile.sh
python3 -I "$R/prepare-fib.py" --source /work/upstream/linux-5.4.238 --out "$A/fib-device-source.json"
python3 -I "$R/compile-fib.py" --source /work/upstream/linux-5.4.238 \
    --image /work/image/Image.private.bin --providers /work/stock-providers \
    --route-reference "$A/legacy-nft-route-compiler.json" --prepared "$A/fib-device-source.json" \
    --jobs "$SCBUILD_JOBS" --out /work/fib-device
cp /work/fib-device/{fib-fixture.elf,legacy-fib-device-compiler.json,retained-fib-probe.o,native-fib-probe.o} "$A/"
for f in /work/fib-device/*.log /work/fib-device/complete-firewall/*.log /work/fib-device/complete-firewall/*.o /work/fib-device/complete-firewall/*.json; do
    cp "$f" "$A/fib-$(basename "$f")"
done
printf '%s\n' 'Complete twenty-object stock-kernel source recomposition with explicit FIB flags consumer; actual inline helper compiled for later bounded offline execution. No replacement Image, module envelope, target loading or full fw4/hardware admission.' > "$A/BUILD-STATUS.txt"
