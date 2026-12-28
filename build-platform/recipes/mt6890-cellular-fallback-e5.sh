#!/bin/bash
set -euo pipefail
# Keep the frozen Alpha inputs and sequencing; add the declared common RX fix.
test "$(sha256sum /work/compiler/e5-kernel.sh | cut -d' ' -f1)" = 99f92dc62e8e03e2e164e26feb51822a9fd85ea91f2b9804e5dc2bf1fb7f8ab0
mv /work/compiler/e5-kernel.sh /work/compiler/e5-kernel-original.sh
cat > /work/compiler/e5-kernel.sh <<'WRAPPER'
#!/bin/bash
set -euo pipefail
C=/work/correction/src/platform/kernel/common/reserved-memory
F=/work/cellular/src/platform/kernel/common/net/cellular
A="$SCBUILD_ARTIFACTS"
python3 -I "$C/tests/check_sspm.py" --reference /work/reference/linux/drivers/misc/mediatek/sspm/v2 --no-sanitize > "$A/sspm-regression-tests.txt" 2>&1
python3 -I "$C/prepare-sspm.py" --tree /work/source/linux --receipt "$A/sspm-source.json"
python3 -I "$F/test_fallback.py" > /work/cellular-source-tests.raw.txt 2>&1
python3 -I /work/cellular/src/platform/kernel/common/tools/canonicalize-test-receipt.py \
    --input /work/cellular-source-tests.raw.txt --output "$A/cellular-source-tests.txt" --policy "$A/cellular-source-test-policy.json"
python3 -I "$F/check-fallback.py" --reference /work/source/linux/drivers/misc/mediatek/eccci/hif/ccci_hif_dpmaif.c \
    --out "$A/cellular-rx-regression.json" --no-sanitize > "$A/cellular-rx-regression.txt" 2>&1
python3 -I "$F/prepare-software-fallback.py" --tree /work/source/linux --out "$A/cellular-rx-source.json"
exec bash /work/compiler/e5-kernel-original.sh
WRAPPER
export SC_KERNEL_VARIANT=e5-250ma
exec bash /work/recipe/src/build-platform/recipes/mt6890-variant-kernel.sh
