#!/bin/bash
set -euo pipefail
L=/work/source/linux
O=/work/output
A="$SCBUILD_ARTIFACTS"
R=/work/recipe/src/platform/kernel
C="$R/common/boot-control/nandx"
N="$L/drivers/mtd/nandx"
P=/work/nandx-transport-probe
mkdir -p "$O" "$A" "$P"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' SOURCE_DATE_EPOCH=0
export PAHOLE=/nonexistent/pahole
unset CROSS_COMPILE CC CXX LD AS HOSTCC HOSTCXX
test "$(gcc -dumpfullversion)" = 15.2.0
python3 -I "$C/check-transport.py" --reference "$N" --no-sanitize --out "$A/transport-model.json" > "$A/model.log" 2>&1
python3 -I "$C/../check-lifetime.py" --no-sanitize --out "$A/provider-lifetime.json" > "$A/lifetime.log" 2>&1
if [ -f "$C/check-binding.py" ]; then
    python3 -I "$C/check-binding.py" --no-sanitize --out "$A/binding-model.json" > "$A/binding.log" 2>&1
fi
cp /work/source/reference/kernel.config "$O/.config"
"$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE '' --disable DEBUG_INFO_BTF --enable NVMEM --enable NVMEM_SYSFS
make -C "$L" O="$O" olddefconfig > "$A/configure-baseline.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/prepare-baseline.log" 2>&1
cat > "$P/Makefile" <<EOF
include $N/Nandx.mk
obj-y := transport_core.o transport_driver.o
obj-m :=
ccflags-y += -I$N/core -I$N/driver/kernel
EOF
compile_nand() {
    local mode=$1
    cp "$N/core/core_io.c" "$P/transport_core.c"
    cp "$N/driver/kernel/driver.c" "$P/transport_driver.c"
    rm -f "$P/transport_core.o" "$P/transport_driver.o"
    for object in core driver; do
        make -C "$L" O="$O" M="$P" -j"$SCBUILD_JOBS" "transport_$object.o" > "$A/$mode-$object.log" 2>&1
        cp "$P/transport_$object.o" "$A/$mode-$object.o"
    done
}
compile_nand baseline
python3 -I "$C/prepare-transport.py" --tree "$L" --out "$A/transport-source.json"
make -C "$L" O="$O" olddefconfig > "$A/configure-unselected.log" 2>&1
compile_nand unselected
"$L/scripts/config" --file "$O/.config" --enable SC_LK_AB0_BOOT_CONTROL --enable SC_LK_AB0_NANDX
make -C "$L" O="$O" olddefconfig > "$A/configure-selected.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/prepare-selected.log" 2>&1
cp "$O/.config" "$A/kernel.config"
compile_nand selected
for name in lk-ab0 transaction control native-nvmem; do
    make -C "$L" O="$O" -j"$SCBUILD_JOBS" "drivers/nvmem/$name.o" > "$A/$name.log" 2>&1
    cp "$O/drivers/nvmem/$name.o" "$A/$name.o"
done
ld -r "$A/selected-core.o" "$A/selected-driver.o" "$A/lk-ab0.o" "$A/transaction.o" "$A/control.o" "$A/native-nvmem.o" -o "$A/nandx-transport-api.o"
nm -u "$A/nandx-transport-api.o" > "$A/native-imports.txt"
nm "$A/selected-core.o" > "$A/selected-symbols.txt"
nm "$A/unselected-core.o" > "$A/unselected-symbols.txt"
python3 -I - "$A" "$R/common/tools/check-warnings.py" <<'PY'
import json,runpy,sys
from pathlib import Path
a=Path(sys.argv[1]);parse=runpy.run_path(sys.argv[2])['parse']
def diagnostics(mode,member):
    filename='core/core_io.c' if member=='core' else 'driver/kernel/driver.c'
    log=(a/f'{mode}-{member}.log').read_text().replace('/work/nandx-transport-probe/transport_'+member+'.c:', 'drivers/mtd/nandx/'+filename+':')
    return parse(log)[0]
warnings={}
for member in ['core','driver']:
    original=diagnostics('baseline',member)
    for mode in ['unselected','selected']:
        actual=diagnostics(mode,member)
        if actual-original:raise ValueError('new/increased diagnostics: '+mode+' '+member+repr(actual-original))
        warnings[mode+'-'+member]=sum(actual.values())
for name in ['lk-ab0','transaction','control','native-nvmem']:
    if ': warning:' in (a/(name+'.log')).read_text():raise ValueError('new frontend diagnostic: '+name)
imports=(a/'native-imports.txt').read_text()
if any(s in imports for s in ['sc_lk_ab0_', 'nandx_ab0_', 'nandx_lk_ab0_']):raise ValueError('unresolved internal transport API')
if ' U nvmem_register\n' not in imports:raise ValueError('native NVMEM provider stub cannot qualify')
for name in ['nandx_ab0_begin','nandx_ab0_arm','nandx_ab0_end','nandx_ab0_allows']:
    if ' T '+name+'\n' not in (a/'selected-symbols.txt').read_text() or name in (a/'unselected-symbols.txt').read_text():
        raise ValueError('selected/unselected scope mismatch: '+name)
config=(a/'kernel.config').read_text()
for name in ['SC_LK_AB0_BOOT_CONTROL','SC_LK_AB0_NANDX','NVMEM','NVMEM_SYSFS','MTD_NANDX_V2']:
    if 'CONFIG_'+name+'=y\n' not in config:raise ValueError('native built-in selector absent: '+name)
(a/'native-transport.json').write_text(json.dumps({'version':1,'scope':'Native built-in object/API compilation, no complete kernel or DT activation',
 'warnings':warnings,'new-or-increased-diagnostics':0,'internal-API-imports-resolved':True,
 'real-native-NVMEM-provider-import-observed':True,'feature-unselected-has-no-scope':True,
 'native-source-model':json.loads((a/'transport-model.json').read_text()),
 'provider-lifetime-model':json.loads((a/'provider-lifetime.json').read_text()),
 'ordinary-MTD-flags-unchanged':True,'rootfs-A-arm-not-reused':True,
 'full-kernel-link-qualified':False,'hardware-accessed':False,'frozen-cohorts-changed':False},indent=2)+'\n')
PY
printf '%s\n' 'Optional private native NAND boot-success transport and unchanged one-byte NVMEM request contract. Selected/unselected real driver/core/frontend object proof. No raw MTD unlock, DT/cohort activation or device access.' > "$A/BUILD-STATUS.txt"
