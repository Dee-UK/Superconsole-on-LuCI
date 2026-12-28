#!/bin/bash
set -euo pipefail
L=${SC_BOOT_CONTROL_TREE:-/work/source/linux}
O=/work/output
A="$SCBUILD_ARTIFACTS"
C=/work/recipe/src/platform/kernel/common/boot-control
mkdir -p "$O" "$A"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' SOURCE_DATE_EPOCH=0
export PAHOLE=/nonexistent/pahole
unset CROSS_COMPILE CC CXX LD AS HOSTCC HOSTCXX
test "$(gcc -dumpfullversion)" = 15.2.0
cp "${SC_BOOT_CONTROL_REFERENCE_CONFIG:-/work/source/reference/kernel.config}" "$O/.config"
"$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE '' --disable DEBUG_INFO_BTF \
    --enable NVMEM --enable NVMEM_SYSFS
make -C "$L" O="$O" olddefconfig > "$A/configure.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/prepare.log" 2>&1
cp "$O/.config" "$A/kernel.config"
python3 -I "$C/check-control.py" --no-sanitize --out "$A/boot-control-request-model.json" > "$A/request-model.log" 2>&1
if [ -f "$C/check-lifetime.py" ]; then
    python3 -I "$C/check-lifetime.py" --no-sanitize --out "$A/provider-lifetime.json" > "$A/lifetime.log" 2>&1
fi
python3 -I "$C/prepare-native.py" --tree "$L" --out "$A/boot-control-source.json"
for name in lk-ab0 transaction control native-nvmem; do
    make -C "$L" O="$O" -j"$SCBUILD_JOBS" "drivers/nvmem/$name.o" > "$A/$name.log" 2>&1
    cp "$O/drivers/nvmem/$name.o" "$A/$name.o"
done
ld -r "$A/lk-ab0.o" "$A/transaction.o" "$A/control.o" "$A/native-nvmem.o" -o "$A/boot-control-api.o"
nm -u "$A/boot-control-api.o" > "$A/native-imports.txt"
gcc --version > "$A/compiler.txt"
python3 -I - "$A" <<'PY'
import hashlib,json,re,sys
from pathlib import Path
a=Path(sys.argv[1])
for name in ['lk-ab0','transaction','control','native-nvmem']:
    log=(a/(name+'.log')).read_text()
    if any(s in log for s in [': warning:',': error:',': fatal error:']):
        raise ValueError('native boot-control compiler diagnostics: '+name)
if 'sc_lk_ab0_' in (a/'native-imports.txt').read_text():
    raise ValueError('unresolved internal boot-control API')
registration = re.findall(r'^\s+U ((?:devm_)?nvmem_register)$', (a/'native-imports.txt').read_text(), re.M)
if len(registration) != 1:
    raise ValueError('native NVMEM registration stub cannot qualify the provider')
config=(a/'kernel.config').read_text()
if any('CONFIG_'+n+'=y\n' not in config for n in ['NVMEM','NVMEM_SYSFS']):
    raise ValueError('native NVMEM and its standard interface must be built in')
if list(a.glob('*.ko')): raise ValueError('unexpected deployable module')
(a/'native-boot-control-api.json').write_text(json.dumps({
 'version':1,'scope':'Native built-in object/API compilation only',
 'objects':{n:hashlib.sha256((a/n).read_bytes()).hexdigest() for n in
 ['lk-ab0.o','transaction.o','control.o','native-nvmem.o','boot-control-api.o']},
 'compiler-warnings':0,'internal-API-imports-resolved':True,'native-NVMEM-registration-import-observed':True,
 'native-NVMEM-registration-import':registration[0],
 'full-kernel-link-qualified':False,'NAND-transport-implemented':False,
 'cohort-or-DT-activated':False,'ordinary-MTD-protection-changed':False,
 'hardware-accessed':False},indent=2)+'\n')
PY
printf '%s\n' 'Optional common boot-success NVMEM frontend, bounded request/query and transaction source/API proof. No NAND backend, Kconfig/DT/profile activation, deployable module, raw partition unlock or device operation.' > "$A/BUILD-STATUS.txt"
