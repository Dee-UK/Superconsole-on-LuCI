#!/bin/bash
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/ppe
A="$SCBUILD_ARTIFACTS"
L=/work/source/linux
O=/work/output
mkdir -p "$A" "$O"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' SOURCE_DATE_EPOCH=0
export PAHOLE=/nonexistent/pahole
unset CROSS_COMPILE CC CXX LD AS HOSTCC HOSTCXX
test "$(uname -m)" = aarch64
test "$(gcc -dumpfullversion)" = 15.2.0
if [ -n "${SC_KERNEL_BASE_CONFIG:-}" ]; then
    cp "$SC_KERNEL_BASE_CONFIG" "$O/.config"
else
case "$SC_KERNEL_SOC" in
    mt6890) cp /work/source/reference/kernel.config "$O/.config" ;;
    mt6990) cp /work/source/artifacts/verified-kernel3/kernel.config "$O/.config" ;;
    *) exit 1 ;;
esac
fi
python3 -I "$P/compat/prepare-path-abi.py" --soc "$SC_KERNEL_SOC" --tree "$L" --baseline "$L/include/linux/sc_ppe_path_before.private.h" --receipt "$A/path-abi-source.json"
python3 -I - "$P" "$L" "$A" <<'PY'
import hashlib,json,sys
from pathlib import Path
p,l,a=map(Path,sys.argv[1:]);lock=json.loads((p/'mdma/tx-format.lock.json').read_text());raw=(p/'mdma/mtk_ppe_mdma_tx.h').read_bytes()
if hashlib.sha256(raw).hexdigest()!=lock['owned-header-sha256']:raise ValueError('formatter source differs')
if hashlib.sha256((p/'ccmni/mtk_ppe_mdma_path.h').read_bytes()).hexdigest()!=json.loads((p/'ccmni/source.lock.json').read_text())['header-sha256']:raise ValueError('path contract header differs')
outputs=[('include/linux/mtk_ppe_mdma_tx.h',raw),('include/linux/mtk_ppe_mdma_path.h',(p/'ccmni/mtk_ppe_mdma_path.h').read_bytes()),('drivers/net/sc_ppe_mdma_tx_probe.c',(p/'mdma/tx-compile.c').read_bytes())]
for name,raw in outputs:
 dest=l/name
 if dest.exists() or dest.is_symlink() or any(x.is_symlink() for x in dest.parents):raise ValueError('formatter output already exists or redirects')
for name,raw in outputs:(l/name).write_bytes(raw)
(a/'formatter-source.json').write_text(json.dumps({'version':1,'owned-header-sha256':lock['owned-header-sha256'],'source-lock-sha256':hashlib.sha256((p/'mdma/tx-format.lock.json').read_bytes()).hexdigest(),'probe-sha256':hashlib.sha256((p/'mdma/tx-compile.c').read_bytes()).hexdigest(),'path-header-sha256':hashlib.sha256((p/'ccmni/mtk_ppe_mdma_path.h').read_bytes()).hexdigest(),'provider-selected':False},indent=2)+'\n')
PY
probe=drivers/net/sc_ppe_mdma_tx_probe.o
object_name=native-tx-formatter.o
if [ "${SC_KERNEL_PPE_ENTRY_LAYOUT:-0}" = 1 ]; then
    python3 -I "$P/mdma/prepare-entry-layout.py" --soc "$SC_KERNEL_SOC" --tree "$L" \
        --reference /work/reference/mt6990-hwnat/src --receipt "$A/entry-layout-source.json"
    probe=drivers/net/sc_ppe_mdma_entry_probe.o
    object_name=native-entry-formatter.o
fi
"$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE '' --disable DEBUG_INFO_BTF
make -C "$L" O="$O" olddefconfig > "$A/configure.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/prepare.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" "$probe" > "$A/compile.log" 2>&1
cp "$O/$probe" "$A/$object_name"
cp "$O/.config" "$A/kernel.config"
gcc --version > "$A/compiler.txt"
readelf -sW "$A/$object_name" > "$A/probe-symbols.txt"
python3 -I "$P/tests/check_path_abi.py" --tree "$L" --baseline "$L/include/linux/sc_ppe_path_before.private.h" > "$A/path-abi.json"
if [ "${SC_KERNEL_PPE_ENTRY_LAYOUT:-0}" = 1 ]; then
    objcopy -O binary --only-section=.sc_ppe_fields "$A/$object_name" "$A/native-field-masks.bin"
fi
python3 -I - "$A" <<'PY'
import json,sys,struct
from pathlib import Path
p=Path(sys.argv[1]);log=(p/'compile.log').read_text()
if 'warning:' in log or 'error:' in log:raise ValueError('native destination formatter diagnostics require review')
proof={'version':1,'native-destination-formatter-object':True,'warning-count':0,'word-structure-bytes':8,'minfo-offset':4,'winfo-offset':6,'contract-version':1,'source-abi-shape-unchanged':True,'provider-selected':False,'mmio-or-dma-operation':False,'product-cohort-changed':False,'hardware-qualified':False}
if (p/'entry-layout-source.json').exists():
 source=json.loads((p/'entry-layout-source.json').read_text())
 masks=(p/'native-field-masks.bin').read_bytes()
 if masks!=struct.pack('<II',source['expected-native-type-mask'],source['expected-native-state-mask']):raise ValueError('actual native bitfield placement differs')
 proof.update({'native-staging-entry-object':True,'source-entry-bytes':96,'source-entry-alignment':4,'source-field-masks-verified':True,'entry-encoder-contract-version':1,'live-table-or-bind':False})
(p/'native-proof.json').write_text(json.dumps(proof,indent=2)+'\n')
PY
printf '%s\n' 'Native MDMA destination words and optional staging-layout probe compiled; ABI/type gates passed. No complete flow serialization, live-table commit, provider, packet or MMIO/DMA operation.' > "$A/BUILD-STATUS.txt"
