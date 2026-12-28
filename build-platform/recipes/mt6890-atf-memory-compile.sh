#!/bin/bash
set -euo pipefail
L=/work/source/linux
O=/work/output
A="$SCBUILD_ARTIFACTS"
C=/work/recipe/src/platform/kernel/common
M="$C/reserved-memory/atf"
D=drivers/misc/mediatek/atf/atf_logger
mkdir -p "$O" "$A"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' SOURCE_DATE_EPOCH=0
export PAHOLE=/nonexistent/pahole
unset CROSS_COMPILE CC CXX LD AS HOSTCC HOSTCXX
test "$(gcc -dumpfullversion)" = 15.2.0
cp /work/source/reference/kernel.config "$O/.config"
"$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE '' --disable DEBUG_INFO_BTF
make -C "$L" O="$O" olddefconfig > "$A/configure.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/prepare.log" 2>&1
cp "$O/.config" "$A/kernel.config"
python3 -I "$M/check.py" --reference "$L/$D.c" --kconfig "$L/drivers/misc/mediatek/atf/Kconfig" --no-sanitize --out "$A/atf-caller-model.json" > "$A/atf-model.log" 2>&1
compile_mode() {
    local stage=$1 mode=$2
    local flags=()
    if test "$mode" = module; then flags=(KCFLAGS=-DMODULE); fi
    make -C "$L" O="$O" -j"$SCBUILD_JOBS" "${flags[@]}" "$D.o" > "$A/$stage-$mode.log" 2>&1
    cp "$O/$D.o" "$A/$stage-$mode.o"
}
compile_mode baseline builtin
compile_mode baseline module
python3 -I "$M/prepare.py" --tree "$L" --receipt "$A/atf-source.json"
compile_mode native builtin
compile_mode native module
python3 -I - "$C" "$A" "$L/$D.c" <<'PY'
import hashlib,json,runpy,sys
from pathlib import Path
c,a,source=map(Path,sys.argv[1:]);parse=runpy.run_path(str(c/'tools/check-warnings.py'))['parse'];lock=json.loads((c/'reserved-memory/atf/source.lock.json').read_text());proof={}
if hashlib.sha256(source.read_bytes()).hexdigest()!=lock['after']:raise ValueError('compiled ATF source differs')
config=(a/'kernel.config').read_text()
if 'CONFIG_OF_RESERVED_MEM=y\n' not in config or 'CONFIG_MTK_ATF_LOGGER=y\n' not in config:raise ValueError('ATF reference configuration differs')
for mode in ['builtin','module']:
 before,old=parse((a/('baseline-'+mode+'.log')).read_text());after,new=parse((a/('native-'+mode+'.log')).read_text());added=after-before
 if added:raise ValueError('new/increased ATF '+mode+' diagnostics: '+repr([new[x] for x in added]))
 proof[mode]={'baseline-warning-count':sum(before.values()),'native-warning-count':sum(after.values()),'new-or-increased-warnings':[]}
(a/'atf-native-qualification.json').write_text(json.dumps({'version':1,'scope':'MT6890 reference-context native ATF object/API gate; no complete E5/Y5 cohort or firmware qualification',
 'source':lock['source'],'before-sha256':lock['before'],'after-sha256':lock['after'],'compiler-modes':proof,
 'module-mode':'Kbuild object compilation with explicit -DMODULE; not a loadable-module ABI admission',
 'full-kernel-link-qualified':False,'both-device-cohorts-qualified':False,'hardware-qualified':False},indent=2)+'\n')
PY
printf '%s\n' 'Native ATF memory/lifetime/source/caller and built-in/module object gate only; frozen kernels unchanged. Complete future E5/Y5 cohorts and hardware qualification remain separate.' > "$A/BUILD-STATUS.txt"
