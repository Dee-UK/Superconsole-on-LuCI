#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/mt6890
L=/work/source/linux
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$R/recipe/reconcile-medmcu-memory.py" --tree "$L" --receipt "$A/medmcu-memory.json"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' KBUILD_BUILD_VERSION=1
for selection in disabled enabled; do
    O="/work/output-$selection"
    mkdir -p "$O"
    cp /work/source/reference/kernel.config "$O/.config"
    "$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE ''
    if [ "$selection" = enabled ]; then verb=enable; else verb=disable; fi
    "$L/scripts/config" --file "$O/.config" --"$verb" MTK_MEDMCU_LK_RESERVED --"$verb" MTK_MEDMCU_V1_SHORT_RESOURCES
    make -s -C "$L" O="$O" olddefconfig > "$A/$selection-kconfig.log" 2>&1
    if grep -Eiq 'error:|recursive dependency' "$A/$selection-kconfig.log"; then cat "$A/$selection-kconfig.log"; exit 1; fi
    for feature in MTK_MEDMCU_LK_RESERVED MTK_MEDMCU_V1_SHORT_RESOURCES; do
        if [ "$selection" = enabled ]; then grep -qx "CONFIG_$feature=y" "$O/.config";
        else ! grep -q "CONFIG_$feature=[ym]" "$O/.config"; fi
    done
    make -C "$L" O="$O" -j"$SCBUILD_JOBS" drivers/misc/mediatek/medmcu/rv33/ > "$A/$selection-compile.log" 2>&1
    test -s "$O/drivers/misc/mediatek/medmcu/rv33/medmcu_helper.o"
    test -s "$O/drivers/misc/mediatek/medmcu/rv33/built-in.a"
    cp "$O/drivers/misc/mediatek/medmcu/rv33/medmcu_helper.o" "$A/medmcu-helper-$selection.o"
    tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner -czf "$A/medmcu-$selection-objects.tar.gz" \
        -C "$O" drivers/misc/mediatek/medmcu/rv33
    cp "$O/.config" "$A/$selection.config"
done
printf '%s\n' 'Native MED-v1 composite objects compiled with both feature selections; not a linked kernel/cohort or Y5 board qualification' > "$A/BUILD-STATUS.txt"
