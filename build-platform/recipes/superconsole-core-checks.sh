#!/bin/bash
# Build the pinned distribution interpreter and execute common core policy tests.
set -euo pipefail
A="$SCBUILD_ARTIFACTS"
mkdir -p /work/src "$A"
mv /work/sdk/openwrt-sdk-* /work/src/openwrt
H=/work/src/openwrt/staging_dir/host
export STAGING_DIR_HOST="$H" STAGING_DIR_HOSTPKG="$H" STAGING_PREFIX="$H"
export PATH="$H/bin:$PATH" PKG_CONFIG_LIBDIR="$H/lib/pkgconfig"
export SOURCE_DATE_EPOCH=1792282260
U=/work/ucode/ucode-2026.01.16~85922056
cmake -S "$U" -B /work/ucode-build -DCMAKE_BUILD_TYPE=Release \
  -DFS_SUPPORT=ON -DIO_SUPPORT=OFF -DMATH_SUPPORT=OFF -DDEBUG_SUPPORT=OFF \
  -DUBUS_SUPPORT=OFF -DUCI_SUPPORT=OFF -DULOOP_SUPPORT=OFF -DLOG_SUPPORT=OFF \
  -DNL80211_SUPPORT=OFF -DRTNL_SUPPORT=OFF -DRESOLV_SUPPORT=OFF \
  -DSTRUCT_SUPPORT=OFF -DSOCKET_SUPPORT=OFF -DDIGEST_SUPPORT=OFF -DZLIB_SUPPORT=OFF \
  > "$A/ucode-configure.log" 2>&1 || { cat "$A/ucode-configure.log"; exit 1; }
cmake --build /work/ucode-build --target ucode fs_lib -j"$SCBUILD_JOBS" > "$A/ucode-build.log" 2>&1 || { cat "$A/ucode-build.log"; exit 1; }
cd /work/product/src/product/superconsole/core/tests
/work/ucode-build/ucode capabilities.uc > "$A/capabilities.json"
/work/ucode-build/ucode jobs.uc > "$A/jobs.json"
/work/ucode-build/ucode -L /work/ucode-build journal.uc > "$A/journal.json"
/work/ucode-build/ucode -L /work/ucode-build registry.uc > "$A/registry.json"
/work/ucode-build/ucode -L /work/ucode-build jobs-service.uc > "$A/jobs-service.json"
python3 -I -c 'import json,sys; d=json.load(open(sys.argv[1])); assert d["passed"] and d["checks"] >= 16' "$A/jobs-service.json"
/work/ucode-build/ucode -L /work/ucode-build jobs-ubus.uc > "$A/jobs-ubus.json"
python3 -I -c 'import json,sys; d=json.load(open(sys.argv[1])); assert d["passed"] and d["checks"] >= 20 and not d["device_access"]' "$A/jobs-ubus.json"
python3 -I - "$A/capabilities.json" "$A/jobs.json" "$A/registry.json" <<'PYTEST'
import json, runpy, sys
check = runpy.run_path('/work/product/src/product/superconsole/api/tests/run.py')['check']
doc = json.load(open(sys.argv[1]))
assert doc['passed'] and doc['checks'] >= 18
for key in ['capabilities', 'unavailable']:
    errors = check(doc[key], key + '.cap.json')
    if errors:
        raise ValueError(errors)
jobs = json.load(open(sys.argv[2]))
assert jobs['passed'] and jobs['checks'] >= 20
for record in jobs['records']:
    errors = check(record, 'transition.job.json')
    if errors:
        raise ValueError(errors)
registry = json.load(open(sys.argv[3]))
assert registry['passed'] and registry['checks'] >= 35 and not registry['device_access']
for record in registry['records']:
    errors = check(record, 'registry.job.json')
    if errors:
        raise ValueError(errors)
print('Core capability, job policy and registry outputs match public v3 contract')
PYTEST
SC_APK_TOOL="$H/bin/apk" sh /work/product/src/product/superconsole/packages/tests/resolve.sh /work/package-resolution > "$A/package-resolution.log" 2>&1 || { tail -60 "$A/package-resolution.log"; exit 1; }
printf '%s\n'   'Common core capability policy, job policy, journal and registry passed on pinned ucode; registry not yet exposed over rpcd' > "$A/BUILD-STATUS.txt"
