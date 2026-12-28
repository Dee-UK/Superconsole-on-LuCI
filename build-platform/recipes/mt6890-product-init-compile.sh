#!/bin/bash
# Offline native BSP integration; no image assembly, module load or device access.
set -euo pipefail
R=/work/recipe/src/platform/kernel/mt6890
L=/work/source/linux
O=/work/output
A="$SCBUILD_ARTIFACTS"
mkdir -p "$O" "$A"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' SOURCE_DATE_EPOCH=0
export PAHOLE=/nonexistent/pahole
unset CROSS_COMPILE CC CXX LD AS HOSTCC HOSTCXX
test "$(gcc -dumpfullversion)" = 15.2.0
python3 -I "$R/recipe/reconcile-power.py" --tree "$L" --receipt "$A/power-source.json"
python3 -I "$R/tests/test_product_init.py" --tree "$L" > "$A/source-lifecycle-tests.log" 2>&1
python3 -I "$R/recipe/reconcile-product-init.py" --tree "$L" --receipt "$A/product-init-source.json"
cp /work/source/reference/kernel.config "$O/.config"
"$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE '' --disable DEBUG_INFO_BTF
targets=(drivers/misc/mediatek/lpm/modules/debug/ drivers/regulator/core.o drivers/regulator/mt6315-regulator.o
    drivers/clk/mediatek/clk-mt6890.o drivers/soc/mediatek/mtk-dvfsrc.o
    drivers/soc/mediatek/mtk-dvfsrc-start.o drivers/pmdomain/mediatek/mtk-scpsys.o)
for mode in product diagnostics deferred; do
    "$L/scripts/config" --file "$O/.config" --disable MTK_BSP_DIAGNOSTICS --disable MTK_LPM_DEVELOPMENT_DEFER
    case "$mode" in
        diagnostics) "$L/scripts/config" --file "$O/.config" --enable DEBUG_KERNEL --enable MTK_BSP_DIAGNOSTICS ;;
        deferred) "$L/scripts/config" --file "$O/.config" --enable DEBUG_KERNEL --enable MTK_LPM_DEVELOPMENT_DEFER ;;
    esac
    make -C "$L" O="$O" olddefconfig > "$A/$mode-configure.log" 2>&1
    make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/$mode-prepare.log" 2>&1
    make -C "$L" O="$O" -j"$SCBUILD_JOBS" "${targets[@]}" > "$A/$mode-compile.log" 2>&1
    cp "$O/.config" "$A/$mode.config"
    cp "$O/drivers/misc/mediatek/lpm/modules/debug/mt6890/mt6890_dbg_init.o" "$A/$mode-lpm-init.o"
done
python3 -I - "$A" <<'PY'
import json,sys
from pathlib import Path
a=Path(sys.argv[1])
for mode in ('product','diagnostics','deferred'):
    s=(a/(mode+'-compile.log')).read_text()
    # Keep the complete log; no global warning suppression or new baseline.
    if 'error:' in s: raise ValueError(mode+' native compilation error')
    config=(a/(mode+'.config')).read_text()
    assert 'CONFIG_MTK_LOW_POWER_MODULE=y' in config
    assert 'CONFIG_MTK_LPM_MODULE_NAME="mt6890"' in config
    for flag,enabled in [('MTK_BSP_DIAGNOSTICS',mode=='diagnostics'),('MTK_LPM_DEVELOPMENT_DEFER',mode=='deferred')]:
        assert ('CONFIG_'+flag+'=y') in config if enabled else ('# CONFIG_'+flag+' is not set') in config
(a/'qualification.json').write_text(json.dumps({'schema':1,'native-object-configurations':['product','diagnostics','deferred'],
    'hardware-qualified':False,'firmware-assembled':False,'frozen-cohorts-changed':False},indent=2)+'\n')
PY
printf '%s\n' 'Native MT6890 product initialization and explicit development selections compile. Source/lifecycle regressions pass. Hardware qualification remains separate.' > "$A/BUILD-STATUS.txt"
