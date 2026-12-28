#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/mt6890
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
# Use the same MED Kconfig definitions as the composed product kernel.
python3 -I "$R/recipe/reconcile-medmcu-memory.py" --tree /work/source/linux --receipt "$A/medmcu-memory.json"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
L=/work/source/linux
for variant in e5-250ma y5-210mu e5-dsa; do
    board=$variant
    args=()
    if [ "$variant" = e5-dsa ]; then
        board=e5-250ma
        args=(--switching dsa-mt7530)
        python3 -I "$R/recipe/reconcile-mac-identity.py" --tree "$L" --receipt "$A/mac-identity.json"
        python3 -I "$R/recipe/reconcile-dsa.py" --tree "$L" --receipt "$A/dsa-source.json"
    fi
    O="/work/config-$variant"
    mkdir -p "$O"
    python3 -I "$R/tools/variant-config.py" "$board" "${args[@]}" > "$O/fragment"
    (
        cd "$O"
        bash /work/source/linux/scripts/kconfig/merge_config.sh -m -O "$O" \
            /work/source/reference/kernel.config "$O/fragment"
    ) > "$A/$variant-merge.log" 2>&1
    if ! make -s -C /work/source/linux O="$O" olddefconfig > "$A/$variant-kconfig.log" 2>&1; then
        cat "$A/$variant-kconfig.log"
        exit 1
    fi
    if grep -Eiq 'error:|recursive dependency' "$A/$variant-kconfig.log"; then
        cat "$A/$variant-kconfig.log"
        exit 1
    fi
    python3 -I "$R/tools/variant-config.py" "$board" "${args[@]}" --check "$O/.config" > "$A/$variant-check.txt"
    cp "$O/.config" "$A/$variant.config"
    if [ "$variant" = e5-dsa ]; then
        make -s -C "$L" O="$O" -j"$SCBUILD_JOBS" net/netfilter/nf_flow_table_core.o
    fi
done
printf '%s\n' 'Native Kconfig storage, switching and MED feature selections passed for both variants; no kernel or board qualification implied' > "$A/BUILD-STATUS.txt"
