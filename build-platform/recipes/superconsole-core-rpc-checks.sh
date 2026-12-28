#!/bin/bash
# superconsole-core rpcd plugin checks on the real pinned ucode (fs + socket modules),
# against a fake modem service socket. No ubus/rpcd daemon, no device.
set -euo pipefail
A="$SCBUILD_ARTIFACTS"
mkdir -p /work/src "$A"
mv /work/sdk/openwrt-sdk-* /work/src/openwrt
H=/work/src/openwrt/staging_dir/host
export STAGING_DIR_HOST="$H" PATH="$H/bin:$PATH" PKG_CONFIG_LIBDIR="$H/lib/pkgconfig" SOURCE_DATE_EPOCH=1792282260
U=/work/ucode/ucode-2026.01.16~85922056
cmake -S "$U" -B /work/ucode-build -DCMAKE_BUILD_TYPE=Release \
  -DFS_SUPPORT=ON -DSOCKET_SUPPORT=ON -DIO_SUPPORT=OFF -DMATH_SUPPORT=OFF -DDEBUG_SUPPORT=OFF \
  -DUBUS_SUPPORT=OFF -DUCI_SUPPORT=OFF -DULOOP_SUPPORT=OFF -DLOG_SUPPORT=OFF \
  -DNL80211_SUPPORT=OFF -DRTNL_SUPPORT=OFF -DRESOLV_SUPPORT=OFF -DSTRUCT_SUPPORT=OFF \
  -DDIGEST_SUPPORT=OFF -DZLIB_SUPPORT=OFF > "$A/ucode-configure.log" 2>&1 || { cat "$A/ucode-configure.log"; exit 1; }
cmake --build /work/ucode-build --target ucode fs_lib socket_lib -j"$SCBUILD_JOBS" > "$A/ucode-build.log" 2>&1 || { tail -40 "$A/ucode-build.log"; exit 1; }
python3 -I /work/product/src/product/superconsole/core/tests/rpc_test.py /work/ucode-build/ucode /work/ucode-build /work/product/src \
  > "$A/rpc-checks.json"
cat "$A/rpc-checks.json"
printf '%s\n' 'superconsole-core rpcd read slice passed on pinned ucode against a fake modem service' \
  'Not an rpcd/ubus or device qualification' > "$A/BUILD-STATUS.txt"
