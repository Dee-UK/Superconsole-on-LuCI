#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/mt6890
C=/work/recipe/src/platform/kernel/common
L=/work/source/linux
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$R/recipe/prepare-reference.py" --tree "$L" --donor /work/donor --receipts "$A"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' KBUILD_BUILD_VERSION=1
export PAHOLE=/nonexistent/pahole
for variant in e5-250ma y5-210mu; do
    O="/work/output-$variant"
    mkdir -p "$O"
    cp /work/source/reference/kernel.config "$O/.config"
    python3 -I "$R/tools/variant-config.py" "$variant" > "/work/$variant.config"
    (cd "$O"; "$L/scripts/kconfig/merge_config.sh" -m -O "$O" "$O/.config" "/work/$variant.config")
    "$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE '' --disable DEBUG_INFO_BTF
    make -C "$L" O="$O" olddefconfig > "$A/$variant-kconfig.log" 2>&1
    python3 -I "$R/tools/variant-config.py" "$variant" --check "$O/.config" > "$A/$variant-selection.txt"
    make -C "$L" O="$O" -j"$SCBUILD_JOBS" drivers/misc/mediatek/eccci/fsm/ccci_fsm_ioctl.o > "$A/$variant-compile.log" 2>&1
    python3 -I "$C/tools/check-warnings.py" --log "$A/$variant-compile.log" \
        --baseline /work/recipe/src/qualification/kernel/compiler-warnings-v1.json \
        --profile "$([ "$variant" = e5-250ma ] && echo e5-250ma-swconfig || echo y5-210mu)" \
        --output "$A/$variant-warnings.json"
    cp "$O/drivers/misc/mediatek/eccci/fsm/ccci_fsm_ioctl.o" "$A/ccci-ioctl-$variant.o"
    cp "$O/.config" "$A/$variant.config"
done
printf '%s\n' 'Actual CCCI ioctl compiled under both declared MT6890 variants; inherited diagnostic gate passed; not a linked kernel, cohort or hardware qualification' > "$A/BUILD-STATUS.txt"
