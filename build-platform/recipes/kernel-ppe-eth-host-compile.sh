#!/bin/bash
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/ppe
L=/work/source/linux
O=/work/output
A="$SCBUILD_ARTIFACTS"
# The same native MED/resource preparation and baseline diagnostics remain gates.
bash /work/recipe/src/build-platform/recipes/kernel-ppe-med-owner-compile.sh
case "$SC_KERNEL_SOC" in
 mt6890) driver=drivers/misc/mediatek/ethernet/mtk_eth_soc.o ;;
 mt6990) driver=drivers/net/ethernet/mediatek/mtk_eth_soc.o ;;
 *) exit 1 ;;
esac
python3 -I "$P/tests/check_native_eth.py" --no-sanitize --native-header "$L/${driver%.o}.h" > "$A/native-ethernet-register-tests.txt" 2>&1
cp "$O/.config" "$A/host-baseline.config"
make -C "$L" O="$O" -j"$SCBUILD_JOBS" "$driver" > "$A/host-baseline-compile.log" 2>&1
python3 -I "$P/host/prepare-native-core.py" --soc "$SC_KERNEL_SOC" --tree "$L" --receipt "$A/native-core-source.json"
python3 -I "$P/host/prepare-native-eth.py" --soc "$SC_KERNEL_SOC" --tree "$L" --receipt "$A/eth-host-source.json"
"$L/scripts/config" --file "$O/.config" --enable NF_CONNTRACK --enable NF_NAT --enable NF_TABLES --enable NF_FLOW_TABLE --enable NFT_FLOW_OFFLOAD --enable MTK_PPE_NATIVE_ETH --disable NET_MEDIATEK_SOC_WED --disable MTK_WED_SUPPORT
case "${SC_KERNEL_NATIVE_PPE_SOFTWARE_RX:-0}" in
 0) "$L/scripts/config" --file "$O/.config" --disable MTK_PPE_NATIVE_SOFTWARE_RX ;;
 1) "$L/scripts/config" --file "$O/.config" --enable MTK_PPE_NATIVE_SOFTWARE_RX ;;
 *) echo 'Invalid native software receive selection' >&2; exit 1 ;;
esac
make -C "$L" O="$O" olddefconfig > "$A/host-configure.log" 2>&1
grep -qx CONFIG_MTK_PPE_NATIVE_ETH=y "$O/.config"
grep -qx CONFIG_MTK_PPE_NATIVE_MED=y "$O/.config"
grep -qx CONFIG_MTK_PPE_RESOURCE_CORE=y "$O/.config"
if [ "${SC_KERNEL_NATIVE_PPE_SOFTWARE_RX:-0}" = 1 ]; then
 grep -qx CONFIG_MTK_PPE_NATIVE_SOFTWARE_RX=y "$O/.config"
fi
! grep -qE '^CONFIG_(HW_NAT|NETFILTER_XT_TARGET_FLOWOFFLOAD|NET_MEDIATEK_SOC_WED|MTK_WED_SUPPORT)=[ym]$' "$O/.config"
make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/host-prepare.log" 2>&1
targets=(drivers/net/mediatek-ppe/mtk_ppe_resources.o drivers/net/mediatek-ppe/mtk_ppe_native_hw.o drivers/net/mediatek-ppe/mtk_ppe_flow_rule.o drivers/net/mediatek-ppe/mtk_ppe_native_flow.o drivers/net/mediatek-ppe/mtk_ppe_native_ft.o drivers/net/mediatek-ppe/mtk_ppe_native_eth.o)
make -C "$L" O="$O" -j"$SCBUILD_JOBS" "$driver" "${targets[@]}" > "$A/host-native-compile.log" 2>&1
cp "$O/$driver" "$A/native-ethernet-driver.o"
for target in "${targets[@]}"; do cp "$O/$target" "$A/$(basename "$target")"; done
cp "$O/.config" "$A/kernel.config"
readelf -SW "$A/mtk_ppe_resources.o" > "$A/resource-builtin-sections.txt"
readelf -rW "$A/native-ethernet-driver.o" > "$A/ethernet-relocations.txt"
readelf -sW "$A/mtk_ppe_native_eth.o" > "$A/host-symbols.txt"
python3 -I - "$A" "$P" <<'PY'
import difflib,json,runpy,sys
from pathlib import Path
a,p=map(Path,sys.argv[1:]);parse=runpy.run_path(str(p.parent/'tools/check-warnings.py'))['parse']
before,old=parse((a/'host-baseline-compile.log').read_text());after,new=parse((a/'host-native-compile.log').read_text());added=after-before
if added:raise ValueError('new/increased native host diagnostics: '+repr([new[n] for n in added]))
if '.initcall4s.init' not in (a/'resource-builtin-sections.txt').read_text():raise ValueError('resource built-in initializer is not after network subsystem level 4')
relocations=(a/'ethernet-relocations.txt').read_text()
for name in ('mtk_ppe_native_eth_create','mtk_ppe_native_eth_setup','mtk_ppe_native_eth_revoke','mtk_ppe_native_eth_pause','mtk_ppe_native_eth_resume','mtk_ppe_native_eth_stop','mtk_ppe_native_eth_put'):
 if name not in relocations:raise ValueError('native Ethernet lifecycle relocation missing: '+name)
(a/'host-config.diff').write_text(''.join(difflib.unified_diff((a/'host-baseline.config').read_text().splitlines(True),(a/'kernel.config').read_text().splitlines(True),fromfile='native-med-baseline',tofile='native-ethernet-host')))
contract=json.loads((p/'host/native-eth-source.lock.json').read_text())['contract']
(a/'eth-host-proof.json').write_text(json.dumps({'version':2,'contract':contract,'native-ethernet-host-and-core-objects':True,'baseline-warning-count':sum(before.values()),'native-warning-count':sum(after.values()),'new-or-increased-warnings':[],'built-in-resource-initcall':'4s','built-in-host-owner':True,'native-ft-entrypoint-relocation':True,'lifecycle-relocations':True,'baseline-software-rx-selected':'CONFIG_MTK_PPE_NATIVE_SOFTWARE_RX=y\n' in (a/'kernel.config').read_text(),'legacy-hnat-xt-wed-excluded':True,'full-kernel-link-qualified':False,'hardware-qualified':False},indent=2)+'\n')
PY
printf '%s\n' 'Native Ethernet host and core object qualification only. Full linked trial cohort, diagnostics and hardware acceptance remain required. No hardware operation.' >> "$A/BUILD-STATUS.txt"
