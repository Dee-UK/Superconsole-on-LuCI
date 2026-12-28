#!/bin/bash
set -euo pipefail
# Retain every immutable Alpha.1 input except the declared pre-compiler SSPM fix.
test "$(sha256sum /work/compiler/e5-kernel.sh | cut -d' ' -f1)" = 99f92dc62e8e03e2e164e26feb51822a9fd85ea91f2b9804e5dc2bf1fb7f8ab0
mv /work/compiler/e5-kernel.sh /work/compiler/e5-kernel-original.sh
cat > /work/compiler/e5-kernel.sh <<'WRAPPER'
#!/bin/bash
set -euo pipefail
C=/work/correction/src/platform/kernel/common/reserved-memory
python3 -I "$C/tests/check_sspm.py" --reference /work/reference/linux/drivers/misc/mediatek/sspm/v2 --no-sanitize > "$SCBUILD_ARTIFACTS/sspm-regression-tests.txt" 2>&1
python3 -I "$C/prepare-sspm.py" --tree /work/source/linux --receipt "$SCBUILD_ARTIFACTS/sspm-source.json"
exec bash /work/compiler/e5-kernel-original.sh
WRAPPER
export SC_KERNEL_VARIANT=e5-250ma
exec bash /work/recipe/src/build-platform/recipes/mt6890-variant-kernel.sh
