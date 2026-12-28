#!/bin/bash
set -euo pipefail
A="$SCBUILD_ARTIFACTS"
P=/work/product/src
D="$P/distribution/openwrt"
T=/work/tree/openwrt
export HOME=/tmp LC_ALL=C TZ=UTC SOURCE_DATE_EPOCH=1792282260
python3 -I "$D/tools/check-locks.py" --root "$P" --tree "$T" > "$A/locks.json"
printf 'CONFIG_TARGET_armsr=y\nCONFIG_TARGET_armsr_armv8=y\n' > /work/reference-target.config
python3 -I "$D/tools/compose-config.py" /work/reference-target.config "$D/common-config/base.config" "$D/common-config/luci.config" --output "$T/.config"
cd "$T"
make defconfig > "$A/defconfig-first.log" 2>&1 || { tail -60 "$A/defconfig-first.log"; exit 1; }
python3 -I "$D/tools/compose-config.py" /work/reference-target.config "$D/common-config/base.config" "$D/common-config/luci.config" --check .config > "$A/required-selections.txt"
cp .config "$A/openwrt.config"
make defconfig > "$A/defconfig-repeat.log" 2>&1
cmp .config "$A/openwrt.config"
./scripts/diffconfig.sh > "$A/openwrt.diffconfig"
printf '%s\n' 'Common OpenWrt package selections retained; repeated defconfig identical' \
  'armsr/armv8 reference configuration only; E5 kernel target, APK closure and firmware assembly remain open' > "$A/BUILD-STATUS.txt"
