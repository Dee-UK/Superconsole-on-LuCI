#!/bin/bash
set -euo pipefail
# Independently identified future cohort; immutable base/board pipelines are inputs.
M=/work/memory/src/platform/kernel/common
A="$SCBUILD_ARTIFACTS"
case "${SC_KERNEL_VARIANT:-}" in
e5-250ma) pipeline=mt6890-variant-kernel.sh; warning_profile=e5-250ma-swconfig ;;
y5-210mu) pipeline=mt6890-y5-native-kernel.sh; warning_profile=y5-210mu ;;
*) echo 'Explicit supported memory-hardening variant required' >&2; exit 1 ;;
esac
test "$(sha256sum /work/compiler/e5-kernel.sh | cut -d' ' -f1)" = 99f92dc62e8e03e2e164e26feb51822a9fd85ea91f2b9804e5dc2bf1fb7f8ab0
mv /work/compiler/e5-kernel.sh /work/compiler/e5-kernel-original.sh
cat > /work/compiler/e5-kernel.sh <<'WRAPPER'
#!/bin/bash
set -euo pipefail
M=/work/memory/src/platform/kernel/common/reserved-memory
A="$SCBUILD_ARTIFACTS"
L=/work/source/linux
python3 -I "$M/tests/check_sspm.py" --reference /work/reference/linux/drivers/misc/mediatek/sspm/v2 --no-sanitize > "$A/sspm-regression-tests.txt" 2>&1
python3 -I "$M/mcupm/check.py" --reference "$L/drivers/misc/mediatek/mcupm/v2/mcupm_driver.c" \
    --no-sanitize --out "$A/mcupm-caller-model.json" > "$A/mcupm-model.log" 2>&1
python3 -I "$M/atf/check.py" --reference "$L/drivers/misc/mediatek/atf/atf_logger.c" \
    --kconfig "$L/drivers/misc/mediatek/atf/Kconfig" --no-sanitize --out "$A/atf-caller-model.json" > "$A/atf-model.log" 2>&1
if test -e "$A/sspm-source.json"; then
    # Current common preparation already owns SSPM. Reuse its exact output;
    # do not apply the same mandatory correction twice or overwrite evidence.
    python3 -I /work/recipe/src/platform/kernel/common/reserved-memory/prepare-sspm.py \
        --tree "$L" --receipt "$A/sspm-source.json" --verify-existing
else
    python3 -I "$M/prepare-sspm.py" --tree "$L" --receipt "$A/sspm-source.json"
fi
python3 -I "$M/mcupm/prepare.py" --tree "$L" --receipt "$A/mcupm-source.json"
python3 -I "$M/atf/prepare.py" --tree "$L" --receipt "$A/atf-source.json"
if test "${SC_KERNEL_NATIVE_MMC:-0}" = 1; then
    N=/work/mmc/src/platform/kernel/common/storage/mediatek
    python3 -I "$N/check.py" --reference "$L/drivers/mmc/host/mtk-sd.c" \
        --stock-reference /work/stock/mtk-sd.private.c --no-sanitize \
        --out "$A/mmc-model.json" > "$A/mmc-model.log" 2>&1
    python3 -I "$N/prepare.py" --tree "$L" --receipt "$A/mmc-source.json"
fi
if test "${SC_KERNEL_MMC_RUNTIME_VCORE:-0}" = 1; then
    test "${SC_KERNEL_NATIVE_MMC:-0}" = 1
    V=/work/mmc-runtime/src/platform/kernel/common/storage/mediatek
    python3 -I "$V/prepare-runtime-vcore.py" --tree "$L" --receipt "$A/mmc-runtime-vcore-source.json"
    python3 -I "$V/check-runtime-vcore.py" "$L/drivers/mmc/host/mtk-sd.c" > "$A/mmc-runtime-vcore-model.log" 2>&1
fi
if test "${SC_KERNEL_DOMAIN_RETENTION:-0}" = 1; then
    test "$SC_KERNEL_VARIANT" = y5-210mu
    test "${SC_KERNEL_NATIVE_MMC:-0}" = 1
    P=/work/power/src/platform/kernel/common/power/consumer
    python3 -I "$P/prepare-native.py" --tree "$L" --soc mt6890 --receipt "$A/domain-retention-source.json"
    python3 -I "$P/check.py" --native-reference "$L/drivers/pmdomain/mediatek/mtk-genpd-consumer.c" \
        --no-sanitize --out "$A/domain-retention-model.json" > "$A/domain-retention-model.log" 2>&1
    test "$SC_KERNEL_CONFIG_FRAGMENT" = /work/native-features.config
    printf '%s\n' CONFIG_MTK_GENPD_CONSUMER=y >> "$SC_KERNEL_CONFIG_FRAGMENT"
fi
exec bash /work/compiler/e5-kernel-original.sh
WRAPPER
if ! bash "/work/recipe/src/build-platform/recipes/$pipeline" > "$A/native-compile.log" 2>&1; then
    tail -60 "$A/native-compile.log"
    exit 1
fi
if test "$SC_KERNEL_VARIANT" = y5-210mu; then
    mv "$A/board-contract-tests.txt" /work/board-contract-tests.raw.txt
    python3 -I "$M/tools/canonicalize-test-receipt.py" --input /work/board-contract-tests.raw.txt \
        --output "$A/board-contract-tests.txt" --policy "$A/board-test-receipt-policy.json"
    if test "${SC_KERNEL_NATIVE_MMC:-0}" = 1; then
        python3 -I /work/mmc/src/platform/kernel/mt6890/tools/qualify-y5-mmc-board.py \
            --tree /work/source/linux --artifacts "$A" --work /work/mmc-board --lk-source /work/lk
    fi
    if test "${SC_KERNEL_DOMAIN_RETENTION:-0}" = 1; then
        storage_tools=/work/power/src/platform/kernel
        storage_args=()
        if test "${SC_KERNEL_NATIVE_PPE:-0}" = 1; then
            storage_tools=/work/recipe/src/platform/kernel
            storage_args=(--profile-overlay /work/recipe/src/devices/y5-210mu/storage-ppe.overlay.json)
        fi
        if test -n "${SC_KERNEL_BOARD_POST_CONTRACT:-}"; then
            storage_tools=/work/recipe/src/platform/kernel
            storage_args+=(--board-post-contract "$SC_KERNEL_BOARD_POST_CONTRACT")
        fi
        if test -n "${SC_KERNEL_PHY_BINDING_CONTRACT:-}"; then
            storage_tools=/work/recipe/src/platform/kernel
            storage_args+=(--phy-binding "$SC_KERNEL_PHY_BINDING_CONTRACT")
        fi
        python3 -I "$storage_tools/mt6890/tools/qualify-y5-storage-board.py" \
            --tree /work/source/linux --artifacts "$A" --work /work/storage-board --lk-source /work/lk "${storage_args[@]}"
    fi
    python3 -I "$M/reserved-memory/qualify.py" --artifacts "$A" --dtb kernel-native-board.dtb \
        --no-dt-container --output "$A/boot-memory.json"
else
    python3 -I "$M/reserved-memory/qualify.py" --artifacts "$A" --output "$A/boot-memory.json"
fi
if test "${SC_KERNEL_NATIVE_MMC:-0}" = 1; then
    python3 -I /work/mmc/src/platform/kernel/common/reserved-memory/qualify.py \
        --artifacts "$A" --dtb kernel-native-board.dtb --dtimg kernel-native-board.dtimg \
        --output "$A/mmc-boot-memory-framed.json"
fi
python3 -I "$M/reserved-memory/qualify-hardening.py" --tree /work/source/linux --artifacts "$A" \
    --baseline /work/memory/src/qualification/kernel/compiler-warnings-v1.json \
    --profile "$warning_profile" --output "$A/memory-hardening-qualification.json"
if test "$SC_KERNEL_VARIANT" = y5-210mu && test "${SC_KERNEL_NATIVE_PPE:-0}" = 1; then
    C=/work/recipe/src/platform/kernel/common
    python3 -I "$C/ppe/host/check-linked.py" --output /work/output --artifacts "$A"
    python3 -I "$C/tools/describe-kernel-identity.py" --vmlinux /work/output/vmlinux \
        --image "$A/Image.gz" --system-map "$A/System.map" --bootstrap /work/product-bootstrap.cpio \
        --embedded /work/output/usr/initramfs_inc_data --notes "$A/kernel.notes" --output "$A/kernel-identity.json"
fi
printf '%s\n' 'Independent MCUPM/ATF memory hardening candidate, retaining common SSPM and native board features.' \
    'Frozen E5 Alpha/PPE/DSA cohorts unchanged. No firmware assembly, hardware qualification or deployment admission from this build.' >> "$A/BUILD-STATUS.txt"
