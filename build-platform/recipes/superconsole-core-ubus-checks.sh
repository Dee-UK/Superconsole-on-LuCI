#!/bin/bash
# superconsole-jobs against real ubusd and rpcd (no device). json-c, libubox, ubus, uci and
# rpcd are built for the worker from the distribution's pinned dl tarballs (CAS
# openwrt-25.12.6-ubus-sources), ucode from its pinned source with the fs, ubus and uloop
# modules, all with the SDK's host cmake. Then tests/jobs_ubus_test.py runs ubusd, rpcd and
# the registry daemon together as the unprivileged build user.
set -euo pipefail
A="$SCBUILD_ARTIFACTS"
mkdir -p /work/src "$A"
mv /work/sdk/openwrt-sdk-* /work/src/openwrt
H=/work/src/openwrt/staging_dir/host
PFX=/work/pfx
export STAGING_DIR_HOST="$H" PATH="$H/bin:$PATH" SOURCE_DATE_EPOCH=1792282260
export PKG_CONFIG_LIBDIR="$PFX/lib/pkgconfig" PKG_CONFIG_PATH="$PFX/lib/pkgconfig"
DL=/work/ubus/dl
cd /work/src
tar -xzf "$DL"/json-c-0.18-nodoc.tar.gz
for t in "$DL"/libubox-*.tar.zst "$DL"/ubus-*.tar.zst "$DL"/uci-*.tar.zst "$DL"/rpcd-*.tar.zst; do zstd -dcq "$t" | tar -x; done
build() {  # build NAME SRC [cmake options]
	local name=$1 src=$2; shift 2
	cmake -S "$src" -B "/work/build-$name" -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PFX" \
		-DCMAKE_INSTALL_LIBDIR=lib -DCMAKE_PREFIX_PATH="$PFX" -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DCMAKE_C_FLAGS="-I$PFX/include -Wno-error" \
		-DCMAKE_EXE_LINKER_FLAGS="-L$PFX/lib -Wl,-rpath,$PFX/lib" -DCMAKE_SHARED_LINKER_FLAGS="-L$PFX/lib -Wl,-rpath,$PFX/lib" \
		"$@" > "$A/$name-configure.log" 2>&1 || { tail -40 "$A/$name-configure.log"; exit 1; }
	cmake --build "/work/build-$name" -j"$SCBUILD_JOBS" > "$A/$name-build.log" 2>&1 || { tail -60 "$A/$name-build.log"; exit 1; }
	cmake --install "/work/build-$name" > "$A/$name-install.log" 2>&1 || { tail -20 "$A/$name-install.log"; exit 1; }
	echo "built $name"
}
build json-c json-c-0.18 -DBUILD_SHARED_LIBS=ON -DBUILD_STATIC_LIBS=OFF -DBUILD_TESTING=OFF -DDISABLE_WERROR=ON
build libubox libubox-* -DBUILD_LUA=OFF -DBUILD_EXAMPLES=OFF
build ubus ubus-* -DBUILD_LUA=OFF -DBUILD_EXAMPLES=OFF
build uci uci-* -DBUILD_LUA=OFF
build rpcd rpcd-* -DFILE_SUPPORT=OFF -DIWINFO_SUPPORT=OFF -DRPCSYS_SUPPORT=OFF -DUCODE_SUPPORT=OFF
[ -x "$PFX/sbin/ubusd" ] && [ -x "$PFX/bin/ubus" ] && [ -x "$PFX/sbin/rpcd" ] || { ls -R "$PFX" | head -60; exit 1; }
U=/work/ucode/ucode-2026.01.16~85922056
cmake -S "$U" -B /work/ucode-build -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH="$PFX" \
  -DCMAKE_C_FLAGS="-I$PFX/include" -DCMAKE_EXE_LINKER_FLAGS="-L$PFX/lib -Wl,-rpath,$PFX/lib" \
  -DCMAKE_SHARED_LINKER_FLAGS="-L$PFX/lib -Wl,-rpath,$PFX/lib" \
  -DFS_SUPPORT=ON -DUBUS_SUPPORT=ON -DULOOP_SUPPORT=ON -DSOCKET_SUPPORT=ON -DIO_SUPPORT=OFF -DMATH_SUPPORT=OFF \
  -DDEBUG_SUPPORT=OFF -DUCI_SUPPORT=ON -DLOG_SUPPORT=OFF -DNL80211_SUPPORT=OFF -DRTNL_SUPPORT=OFF \
  -DRESOLV_SUPPORT=OFF -DSTRUCT_SUPPORT=OFF -DDIGEST_SUPPORT=OFF -DZLIB_SUPPORT=OFF > "$A/ucode-configure.log" 2>&1 \
  || { tail -40 "$A/ucode-configure.log"; exit 1; }
cmake --build /work/ucode-build --target ucode fs_lib ubus_lib uloop_lib socket_lib uci_lib -j"$SCBUILD_JOBS" > "$A/ucode-build.log" 2>&1 \
  || { tail -60 "$A/ucode-build.log"; exit 1; }
ls /work/ucode-build/*.so
# ubusd stamps each caller with its user name; the sandbox user has no passwd entry, so the
# daemons run in a user namespace as (mapped) root, the identity rpcd and radiod have on a
# device. Non-executor users are covered by tests/jobs-ubus.uc.
# ubusd also creates its compiled-in socket directory (/var/run/ubus) whatever -s names, so
# the namespace gets a private tmpfs on /run.
unshare -rm sh -c 'mount -t tmpfs tmpfs /run && exec python3 -I "$@"' sh \
  /work/product/src/product/superconsole/core/tests/jobs_ubus_test.py "$PFX" /work/ucode-build/ucode \
  /work/ucode-build /work/product/src | tee "$A/jobs-ubus-checks.json"
python3 -I -c 'import json,sys; d=json.load(open(sys.argv[1])); assert d["passed"] and d["checks"] >= 24 and not d["device_access"]' "$A/jobs-ubus-checks.json"
printf '%s\n' 'superconsole-jobs qualified against real ubusd and rpcd built from the pinned sources: session-user propagation, executor admission, rpcd ACL gate, deadline timer, events, crash durability' \
  'Not a device qualification; not yet packaged' > "$A/BUILD-STATUS.txt"

# The same pinned runtime also exercises the core facade and real UCI persistence.
LD_LIBRARY_PATH="$PFX/lib:/work/ucode-build${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
SUPERCONSOLE_TEST_REQUIRE_UCI=1 python3 -I \
  /work/product/src/product/superconsole/core/tests/rpc_test.py /work/ucode-build/ucode \
  /work/ucode-build /work/product/src > "$A/rpc-checks.json"
cat "$A/rpc-checks.json"
