#!/bin/bash
set -euo pipefail
L=/work/source/linux
O=/work/output
A="$SCBUILD_ARTIFACTS"
K=/work/recipe/src/platform/kernel
C="$K/common"
P="$C/ppe"
mkdir -p "$O"
python3 -I - "$C" "$L" "$A" <<'PY'
import json,runpy,sys
from pathlib import Path
c,l,a=map(Path,sys.argv[1:]);api=runpy.run_path(str(c/'source/compose.py'));entries=api['inventory'](l)
identity=api['identity'](entries)
if identity!='a2772fd3970a8574ab9a8f417a2870821ca73f6b868e223bc0ddd56551fbbc41' or len(entries)!=91744:raise ValueError('native PPE common source input differs')
(a/'native-ppe-source-input.json').write_text(json.dumps({'version':1,'source-inventory-sha256':identity,'entries':len(entries)},indent=2)+'\n')
PY
python3 -I "$P/compat/prepare-path-abi.py" --soc mt6990 --tree "$L" --baseline "$L/include/linux/sc_ppe_path_before.private.h" --receipt "$A/path-abi-source.json"
python3 -I "$P/ccmni/prepare-native-path.py" --soc mt6990 --tree "$L" --receipt "$A/native-path-source.json"
python3 -I "$P/core/prepare-resources.py" --soc mt6990 --tree "$L" --receipt "$A/resource-source.json"
python3 -I "$P/host/prepare-native-core.py" --soc mt6990 --tree "$L" --receipt "$A/native-core-source.json"
python3 -I "$P/mdma/prepare-native-med.py" --soc mt6990 --tree "$L" --receipt "$A/med-owner-source.json"
python3 -I "$P/host/prepare-native-eth.py" --soc mt6990 --tree "$L" --receipt "$A/eth-host-source.json"
python3 -I "$C/tools/prepare-empty-initramfs.py" --output /work/product-bootstrap.cpio --receipt "$A/bootstrap.json"
python3 -I "$C/tools/merge-config-policy.py" --output /work/native-ppe-policy.config --allow-override CONFIG_LOCALVERSION \
    "$K/mt6990/config/common-crc.config" "$C/config/native-ppe-trial.config" "$K/mt6990/config/native-ppe-candidate.config"
cp /work/config/kernel.config "$O/.config"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' SOURCE_DATE_EPOCH=0
export PAHOLE=/nonexistent/pahole
unset CROSS_COMPILE CC CXX LD AS HOSTCC HOSTCXX
test "$(gcc -dumpfullversion)" = 15.2.0
(cd "$O"; "$L/scripts/kconfig/merge_config.sh" -m -O "$O" "$O/.config" /work/native-ppe-policy.config) > "$A/configure.log" 2>&1
make -C "$L" O="$O" olddefconfig >> "$A/configure.log" 2>&1
cp "$O/.config" "$A/kernel.config"
cp /work/native-ppe-policy.config "$A/native-ppe-policy.config"
make -s -C "$L" O="$O" kernelrelease > "$A/kernel.release"
python3 -I - "$C" "$L" "$A" <<'PY'
import hashlib,json,runpy,sys
from pathlib import Path
c,l,a=map(Path,sys.argv[1:]);cfg=runpy.run_path(str(c/'tools/verify-config-transition.py'))['settings']
before=cfg(Path('/work/config/kernel.config').read_bytes());after=cfg((a/'kernel.config').read_bytes());policy=cfg((a/'native-ppe-policy.config').read_bytes())
for k,v in policy.items():
 if after.get(k,'n')!=v:raise ValueError('native PPE requested setting refused: '+k)
if (a/'kernel.release').read_text().strip()!='6.18.44-sc-mt6990.4':raise ValueError('native PPE kernel release differs')
changes={k:{'before':before.get(k,'n'),'after':after.get(k,'n'),'classification':'explicit' if k in policy else 'derived-review-required'} for k in sorted(before.keys()|after.keys()) if before.get(k,'n')!=after.get(k,'n')}
api=runpy.run_path(str(c/'source/compose.py'));entries=api['inventory'](l)
(a/'native-ppe-config-inspection.json').write_text(json.dumps({'version':1,'scope':'Source/configuration inspection only; derived changes require explicit review before any full kernel admission','soc':'mt6990','changes':changes,'all-explicit-requests-met':True,'full-kernel-compiled':False,'firmware-assembly-admitted':False,'hardware-qualified':False},indent=2)+'\n')
(a/'native-ppe-prepared-source.json').write_text(json.dumps({'version':1,'source-inventory-sha256':api['identity'](entries),'entries':len(entries),'kernel-source-input':'mt6990-common-source-v1','all-preparations-strict-pre-postimages':True,'next-mandatory-source-stage':'The existing common mt76 EEPROM preparation still applies once before full compilation','full-kernel-compiled':False,'hardware-qualified':False},indent=2)+'\n')
PY
# No object cache or unique engineering edit needs retention: exact prepared
# source and all inspection outputs become independently verifiable artifacts.
tar -C /work/source --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner -cf - linux | zstd -T1 -8 -o "$A/mt6990-native-ppe-source.tar.zst"
printf '%s\n' 'Source/configuration inspection only: no full kernel/module ABI or hardware admission. All derived Kconfig changes require explicit review before the native PPE compiler packet.' > "$A/BUILD-STATUS.txt"
