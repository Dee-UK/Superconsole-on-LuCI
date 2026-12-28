#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/mt6890
L=/work/source/linux-6.12.112
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A" /work/output
python3 -I "$R/recipe/repair-timer-irq.py" --tree "$L" --receipt "$A/timer-irq.json"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=mt6890-lifecycle
export KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' KBUILD_BUILD_VERSION=1
make -s -C "$L" O=/work/output defconfig > "$A/kconfig.log" 2>&1
"$L/scripts/config" --file /work/output/.config --enable ARCH_MEDIATEK --enable MTK_TIMER
make -s -C "$L" O=/work/output olddefconfig >> "$A/kconfig.log" 2>&1
grep -qx 'CONFIG_MTK_TIMER=y' /work/output/.config
make -C "$L" O=/work/output -j"$SCBUILD_JOBS" drivers/clocksource/timer-mediatek.o > "$A/compile.log" 2>&1
cp /work/output/drivers/clocksource/timer-mediatek.o "$A/"
cp /work/output/.config "$A/kernel.config"
printf '%s\n' 'Native timer IRQ callback guard compiled; separate sanitizer gate required' \
    'Single-object gate, not a linked firmware/cohort or hardware qualification' > "$A/BUILD-STATUS.txt"
