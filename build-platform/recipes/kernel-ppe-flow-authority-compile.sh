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
case "$SC_KERNEL_SOC" in
    mt6890) cp /work/source/reference/kernel.config "$O/.config" ;;
    mt6990) cp /work/source/artifacts/verified-kernel3/kernel.config "$O/.config" ;;
    *) exit 1 ;;
esac
python3 -I "$P/compat/prepare-flow-authority.py" --soc "$SC_KERNEL_SOC" --tree "$L" --receipt "$A/flow-source.json"
python3 -I - /work/recipe/src/platform/kernel/mt6890/tests/source_tools.py "$L" <<'PY'
from pathlib import Path
import runpy,sys
function=runpy.run_path(sys.argv[1])['function'];tree=Path(sys.argv[2])
directory=tree/'drivers/net/ethernet/mediatek';source=(directory/'mtk_wed.c').read_text()
includes='\n'.join(line for line in source.splitlines() if line.startswith('#include'))
probe=directory/'sc_ppe_wed_dispatch_probe.c'
if probe.exists():raise ValueError('WED dispatcher probe already exists')
# Actual WED dispatcher and real kernel headers, modelled backend only. Do not
# enable the currently unqualified vendor/native WED implementations to get a probe.
probe.write_text(includes+'''
static int mtk_wed_setup_tc_block(struct mtk_wed_hw *hw,struct net_device *dev,
                                struct flow_block_offload *f)
{ return -EOPNOTSUPP; }
'''+function(source,'mtk_wed_setup_tc')+'''
int sc_ppe_wed_dispatch_probe(struct mtk_wed_device *,struct net_device *,enum tc_setup_type,void *);
int sc_ppe_wed_dispatch_probe(struct mtk_wed_device *wed,struct net_device *dev,enum tc_setup_type type,void *data)
{ return mtk_wed_setup_tc(wed,dev,type,data); }
''')
PY
"$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE '' --disable DEBUG_INFO_BTF
make -C "$L" O="$O" olddefconfig > "$A/configure.log" 2>&1
make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/prepare.log" 2>&1
objects=(drivers/net/ethernet/mediatek/mtk_ppe_offload.o)
# MT6890's preserved Kconfig declares WED owned by drivers/misc/mediatek/wed
# and leaves this native header API disabled. Do not enable a competing provider
# or invent .hw fields merely to make a test compile.
if grep -qx 'CONFIG_NET_MEDIATEK_SOC_WED=y' "$O/.config"; then
    objects+=(drivers/net/ethernet/mediatek/sc_ppe_wed_dispatch_probe.o)
    wed_headers=true
else
    wed_headers=false
fi
make -C "$L" O="$O" -j"$SCBUILD_JOBS" "${objects[@]}" > "$A/compile.log" 2>&1
cp "$O/drivers/net/ethernet/mediatek/mtk_ppe_offload.o" "$A/native-ppe-offload.o"
if [ "$wed_headers" = true ]; then
    cp "$O/drivers/net/ethernet/mediatek/sc_ppe_wed_dispatch_probe.o" "$A/wed-dispatch-probe.o"
fi
python3 -I - "$SC_KERNEL_SOC" "$wed_headers" "$A/native-proof.json" <<'PYPROOF'
import json,sys
from pathlib import Path
Path(sys.argv[3]).write_text(json.dumps({'version':1,'soc':sys.argv[1],
    'actual-native-ethernet-object':True,'wed-dispatch-native-headers':sys.argv[2]=='true',
    'wed-backend':'modelled when probe is compiled; never a full WED driver',
    'unselected-wed-api':'Retain disabled provider; no claim of native WED header/backend qualification',
    'product-cohort-changed':False,'hardware-qualified':False},indent=2)+'\n')
PYPROOF
cp "$O/.config" "$A/kernel.config"
gcc --version > "$A/compiler.txt"
printf '%s\n' "Actual $SC_KERNEL_SOC native PPE offload object compiled; WED native header probe=$wed_headers, backend modelled where compiled; see native-proof.json. No full WED driver or provider/cohort qualification" > "$A/BUILD-STATUS.txt"
