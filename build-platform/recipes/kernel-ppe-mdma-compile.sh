#!/bin/bash
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/ppe
L=/work/source/linux
O=/work/output
A="$SCBUILD_ARTIFACTS"
case "$SC_PPE_SOC" in
    mt6890) config=/work/source/reference/kernel.config ;;
    mt6990) config=/work/source/artifacts/verified-kernel3/kernel.config ;;
    *) echo 'Unknown native PPE source family' >&2; exit 1 ;;
esac
mkdir -p "$O" "$A" /work/compile
python3 -I - "$P" "$L" "$SC_PPE_SOC" "$A" <<'PY'
import hashlib,json,pathlib,sys
p,l,soc,a=map(pathlib.Path,sys.argv[1:]);soc=str(soc)
lock=json.loads((p/'mdma/source.lock.json').read_text());raw=(l/lock['path']).read_bytes()
assert hashlib.sha256(raw).hexdigest()==lock['sources'][soc]['sha256']
(a/'source-proof.json').write_text(json.dumps({'soc':soc,'source':lock['sources'][soc],'scope':lock['scope'],'decoder-sha256':hashlib.sha256((p/'mdma/mtk_ppe_mdma.h').read_bytes()).hexdigest(),'hardware-qualified':False},indent=2)+'\n')
PY
cp "$config" "$O/.config"
"$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE '' --disable DEBUG_INFO_BTF
cp "$P/mdma/mtk_ppe_mdma.h" /work/compile/
cp "$P/tests/mdma-compile.c" /work/compile/sc_ppe_mdma_check.c
printf '%s\n' 'obj-m += sc_ppe_mdma_check.o' > /work/compile/Makefile
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' KBUILD_BUILD_VERSION=1
export PAHOLE=/nonexistent/pahole
make -C "$L" O="$O" olddefconfig > "$A/kconfig.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" modules_prepare > "$A/prepare.log" 2>&1
make -C "$L" O="$O" M=/work/compile sc_ppe_mdma_check.o > "$A/compile.log" 2>&1
test -s /work/compile/sc_ppe_mdma_check.o
! grep -Ei 'warning:|error:' "$A/compile.log"
cp /work/compile/sc_ppe_mdma_check.o "$A/"
cp "$O/.config" "$A/kernel.config"
gcc --version > "$A/compiler.txt"
printf '%s\n' 'Common MDMA decoder compiles against native kernel headers; no linked product, DMA ring access, flow binding or hardware operation' > "$A/BUILD-STATUS.txt"
