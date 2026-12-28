#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/mt6990
C=/work/recipe/src/platform/kernel/common
L=/work/source/linux
O=/work/config-output
A="$SCBUILD_ARTIFACTS"
BASE=/work/config/kernel.config
mkdir -p "$O" "$A"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' KBUILD_BUILD_VERSION=1 SOURCE_DATE_EPOCH=0
unset CROSS_COMPILE CC CXX LD AS HOSTCC HOSTCXX
test "$(uname -m)" = aarch64
test "$(gcc -dumpfullversion)" = 15.2.0
printf '%s\n' '7dc203381674814c246f3775e03b897b40cea094865df28b9e901ec12ed2aff5  '"$BASE" | sha256sum -c -
python3 -I "$C/tools/merge-config-policy.py" --output /work/candidate-policy.config --allow-override CONFIG_LOCALVERSION \
    "$R/config/common-crc.config" "$C/config/wireless-mt7996.config" "$R/config/wireless-candidate.config"
(cd "$O"; "$L/scripts/kconfig/merge_config.sh" -m -O "$O" "$BASE" /work/candidate-policy.config)
make -C "$L" O="$O" olddefconfig > "$A/configure.log" 2>&1
cp "$O/.config" "$A/kernel.config"
cp /work/candidate-policy.config "$A/candidate-policy.config"
python3 -I - "$C" "$BASE" "$O/.config" "$A" <<'PY'
import hashlib,json,sys
from pathlib import Path
c,base,candidate,a=map(Path,sys.argv[1:])
def read(path):
 values={}
 for line in path.read_text().splitlines():
  if line.startswith('CONFIG_') and '=' in line:
   k,v=line.split('=',1);values[k]=v
  elif line.startswith('# CONFIG_') and line.endswith(' is not set'):
   values[line[2:-11]]='n'
 return values
before,after=read(base),read(candidate)
required={'CONFIG_MODVERSIONS':'y','CONFIG_MT7996E':'m','CONFIG_MT76_CORE':'m','CONFIG_MT76_CONNAC_LIB':'m','CONFIG_MAC80211':'m','CONFIG_CFG80211':'m','CONFIG_LOCALVERSION':'"-sc-mt6990.2"'}
missing={k:after.get(k,'n') for k,v in required.items() if after.get(k,'n')!=v}
if missing:raise ValueError('wireless candidate prerequisites unresolved: '+str(missing))
changes={k:{'before':before.get(k),'after':after.get(k)} for k in sorted(before.keys()|after.keys()) if before.get(k)!=after.get(k)}
(a/'config-deltas.private.json').write_text(json.dumps({'version':1,'before-sha256':hashlib.sha256(base.read_bytes()).hexdigest(),'after-sha256':hashlib.sha256(candidate.read_bytes()).hexdigest(),'changes':changes,'scope':'Kconfig resolution only; review dependency closure before compiler admission','compiler-qualified':False,'firmware-ready':False,'hardware-qualified':False},indent=2)+'\n')
PY
gcc --version > "$A/compiler.txt"
printf '%s\n' 'Pinned common-source Kconfig resolution only. No kernel compilation, module ABI, firmware inventory, fitted-radio identity or hardware qualification is claimed.' > "$A/BUILD-STATUS.txt"
