#!/bin/bash
set -euo pipefail
# Reuse the exact native.1 composition/compiler/board pipeline. Apply the common
# checked SSPM implementation before compilation, never a Y5-specific PM bypass.
test "$(sha256sum /work/compiler/e5-kernel.sh | cut -d' ' -f1)" = 99f92dc62e8e03e2e164e26feb51822a9fd85ea91f2b9804e5dc2bf1fb7f8ab0
mv /work/compiler/e5-kernel.sh /work/compiler/e5-kernel-original.sh
cat > /work/compiler/e5-kernel.sh <<'WRAPPER'
#!/bin/bash
set -euo pipefail
C=/work/qualification/src/platform/kernel/common/reserved-memory
python3 -I "$C/tests/check_sspm.py" --reference /work/reference/linux/drivers/misc/mediatek/sspm/v2 --no-sanitize > "$SCBUILD_ARTIFACTS/sspm-regression-tests.txt" 2>&1
python3 -I "$C/prepare-sspm.py" --tree /work/source/linux --receipt "$SCBUILD_ARTIFACTS/sspm-source.json"
exec bash /work/compiler/e5-kernel-original.sh
WRAPPER
bash /work/recipe/src/build-platform/recipes/mt6890-y5-native-kernel.sh
C=/work/qualification/src/platform/kernel/common
mv "$SCBUILD_ARTIFACTS/board-contract-tests.txt" /work/board-contract-tests.raw.txt
python3 -I "$C/tools/canonicalize-test-receipt.py" --input /work/board-contract-tests.raw.txt \
 --output "$SCBUILD_ARTIFACTS/board-contract-tests.txt" --policy "$SCBUILD_ARTIFACTS/board-test-receipt-policy.json"
python3 -I "$C/reserved-memory/qualify.py" --artifacts "$SCBUILD_ARTIFACTS" \
 --dtb kernel-native-board.dtb --no-dt-container --output "$SCBUILD_ARTIFACTS/boot-memory.json"
printf '%s\n' 'Common checked SSPM memory correction, native board/layout proof and canonical test receipt; no boot-container/firmware-assembly or hardware qualification claimed.' >> "$SCBUILD_ARTIFACTS/BUILD-STATUS.txt"
