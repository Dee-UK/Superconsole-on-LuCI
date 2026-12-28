#!/bin/bash
set -euo pipefail
L=/work/source/linux
O=/work/output
A="$SCBUILD_ARTIFACTS"
C=/work/recipe/src/platform/kernel/common
W="$C/reserved-memory/wed"
D=drivers/net/ethernet/mediatek/mtk_wed_mcu
mkdir -p "$O" "$A"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' SOURCE_DATE_EPOCH=0
export PAHOLE=/nonexistent/pahole
unset CROSS_COMPILE CC CXX LD AS HOSTCC HOSTCXX
test "$(uname -m)" = aarch64
test "$(gcc -dumpfullversion)" = 15.2.0
case "$SC_KERNEL_SOC" in
    mt6890) cp /work/source/reference/kernel.config "$O/.config" ;;
    mt6990) cp /work/config/kernel.config "$O/.config" ;;
    *) exit 1 ;;
esac
"$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE '' --disable DEBUG_INFO_BTF
make -C "$L" O="$O" olddefconfig > "$A/configure.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/prepare.log" 2>&1
cp "$O/.config" "$A/kernel.config"
python3 -I "$W/check.py" --reference "$L/drivers/net/ethernet/mediatek" --soc "$SC_KERNEL_SOC" \
    --no-sanitize --out "$A/wed-parser-model.json" > "$A/wed-model.log" 2>&1
compile_mode() {
    local stage=$1 mode=$2
    local flags=() extra=""
    # MT6890's maintained product disables WED, hiding the native API types.
    # Expose those types only for this direct leaf-object experiment; do not
    # select a WED provider or pretend this is a product configuration/link.
    if test "$SC_KERNEL_SOC" = mt6890; then extra="-DCONFIG_NET_MEDIATEK_SOC_WED=1"; fi
    if test "$mode" = module; then extra="${extra:+$extra }-DMODULE"; fi
    if test -n "$extra"; then flags=("KCFLAGS=$extra"); fi
    make -C "$L" O="$O" -j"$SCBUILD_JOBS" "${flags[@]}" "$D.o" > "$A/$stage-$mode.log" 2>&1
    cp "$O/$D.o" "$A/$stage-$mode.o"
}
compile_mode baseline builtin
compile_mode baseline module
python3 -I "$W/prepare.py" --soc "$SC_KERNEL_SOC" --tree "$L" --receipt "$A/wed-source.json"
compile_mode native builtin
compile_mode native module
gcc --version > "$A/compiler.txt"
python3 -I - "$C" "$A" "$L/$D.c" "$SC_KERNEL_SOC" <<'PY'
import hashlib,json,runpy,struct,sys
from pathlib import Path
c,a,source=map(Path,sys.argv[1:4]);soc=sys.argv[4];parse=runpy.run_path(str(c/'tools/check-warnings.py'))['parse'];lock=json.loads((c/'reserved-memory/wed/source.lock.json').read_text());proof={}
if hashlib.sha256(source.read_bytes()).hexdigest()!=lock['sources'][soc]['after']:raise ValueError('compiled WED source differs')
for mode in ['builtin','module']:
 before,old=parse((a/('baseline-'+mode+'.log')).read_text());after,new=parse((a/('native-'+mode+'.log')).read_text());added=after-before
 if added:raise ValueError('new/increased WED '+mode+' diagnostics: '+repr([new[x] for x in added]))
 raw=(a/('native-'+mode+'.o')).read_bytes()
 if raw[:6]!=b'\x7fELF\x02\x01' or struct.unpack_from('<H',raw,18)[0]!=183:raise ValueError('native AArch64 object absent')
 proof[mode]={'baseline-warning-count':sum(before.values()),'native-warning-count':sum(after.values()),'new-or-increased-warnings':[]}
(a/'wed-native-qualification.json').write_text(json.dumps({'version':1,'soc':soc,'scope':'Native WED parser/source/caller built-in/module object gate only; no WED provider or product cohort selection',
 'source':lock['source'],'before-sha256':lock['sources'][soc]['before'],'after-sha256':lock['sources'][soc]['after'],'compiler-modes':proof,
 'module-mode':'Kbuild leaf object with explicit -DMODULE; not loadable-module ABI admission',
 'MT6890-leaf-API-compiler-flag':'-DCONFIG_NET_MEDIATEK_SOC_WED=1' if soc=='mt6890' else None,
 'product-WED-selection-changed':False,
 'full-kernel-link-qualified':False,'WED-hardware-qualified':False,'frozen-cohorts-changed':False,'hardware-qualified':False},indent=2)+'\n')
PY
printf '%s\n' 'Native WED firmware parser memory-safety object/API gate only; no WED enablement, full product cohort, firmware loading or hardware operation. First native PPE trials and frozen cohorts unchanged.' > "$A/BUILD-STATUS.txt"
