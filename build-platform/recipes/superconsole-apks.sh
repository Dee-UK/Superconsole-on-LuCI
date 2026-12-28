#!/bin/bash
# Native APKs for application-only changes, without a distribution build: the product feed is
# composed exactly as the image composes it (compose_product_feed: provenance-checked system UI
# layer, T750 backend, UI, theme, radio source), then the pinned OpenWrt SDK builds
# ${SC_PACKAGES} (default: every package of the product feed) offline. The packages are those
# an image built from the same source would install; kernel, base distribution and device
# composition are not touched. Artifacts: the APKs, their adbdump and an install test.
set -euo pipefail
umask 022
: "${SC_PLATFORM_PACKAGES:=}" "${SC_PACKAGES:=}" "${SOURCE_DATE_EPOCH:?}"
W=/work
A="$SCBUILD_ARTIFACTS"
P="$W/product/src"
D="$P/distribution/openwrt"
export HOME=/tmp TZ=UTC LC_ALL=C SOURCE_DATE_EPOCH
test "$(id -u)" != 0 || { echo "ERROR: must not run as root"; exit 1; }

SDK=$(ls -d "$W"/sdk/openwrt-sdk-*/ | head -1)
T="$W/tree/openwrt"
test -d "$SDK" && test -d "$T/dl" && test -d "$T/feeds/packages" && test -d "$T/feeds/luci"
# Platform-only APKs do not depend on the application tree or its metadata.
if [ -n "$SC_PACKAGES" ] || [ -z "$SC_PLATFORM_PACKAGES" ]; then
    source "$P/product/superconsole/packages/compose-feed.sh"
    sc_feed_packages=${SC_PACKAGES:-'*'}
    compose_product_feed "$W/product-feed" "$T/feeds/luci/LICENSE" "$sc_feed_packages"
else
    mkdir -p "$W/product-feed"
fi
case " $SC_PACKAGES $SC_PLATFORM_PACKAGES " in
  *" luci-app-package-manager "*)
    patch --batch --fuzz=0 -d "$T/feeds/luci" -p1 < "$D/patches/luci/002-read-only-software.patch" ;;
esac
case " $SC_PACKAGES " in
  *" firewall4 "*)
    for patchfile in "$D"/patches/firewall4/*.patch; do
      patch --batch --fuzz=0 -d "$T" -p1 < "$patchfile"
    done ;;
esac
# Optional separately selected runtime/platform APKs use the same distribution
# feed and native SDK, rather than rebuilding a firmware image for an app update.
if [ -n "$SC_PLATFORM_PACKAGES" ]; then
    if [ -d "$W/private-runtime" ]; then export SC_PRIVATE_DIR="$W/private-runtime"; fi
    cp -R "$D/feed" "$W/platform-feed"
fi

cd "$SDK"
rm -rf feeds package/feeds
rm -rf dl && ln -s "$T/dl" dl
if [ -d "$W/product-feed/superconsole-radiod/src" ]; then
    : "${GO_BOOTSTRAP_FILE:?}" "${GO_BOOTSTRAP_SHA256:?}"
    echo "$GO_BOOTSTRAP_SHA256  dl/$GO_BOOTSTRAP_FILE" | sha256sum -c -
    rm -rf "$W/go-bootstrap" && mkdir -p "$W/go-bootstrap"
    tar -C "$W/go-bootstrap" -xzf "dl/$GO_BOOTSTRAP_FILE"
fi
# SDK ships toolchain/kernel definitions, not the base Lua/JSON-C sources.
# Use the same pinned tree as the distribution for native build dependencies.
cat > feeds.conf <<EOF
src-link base $T/package
src-link packages $T/feeds/packages
src-link luci $T/feeds/luci
src-link superconsole $W/product-feed
EOF
if [ -n "$SC_PLATFORM_PACKAGES" ]; then
    printf 'src-link superconsole_dist %s/platform-feed\n' "$W" >> feeds.conf
fi
./scripts/feeds update -a > "$A/feeds-update.log" 2>&1
if [ -n "$SC_PACKAGES$SC_PLATFORM_PACKAGES" ]; then
    # Native feeds resolves dependencies; don't install unrelated feed packages.
    ./scripts/feeds install $SC_PACKAGES $SC_PLATFORM_PACKAGES > "$A/feeds-install.log" 2>&1
else
    ./scripts/feeds install -a > "$A/feeds-install.log" 2>&1
fi
if [ -z "$SC_PACKAGES$SC_PLATFORM_PACKAGES" ]; then
    SC_PACKAGES=$(for m in "$W"/product-feed/*/Makefile; do basename "$(dirname "$m")"; done)
fi
SC_PACKAGES="$SC_PACKAGES $SC_PLATFORM_PACKAGES"
make defconfig > /dev/null
if [ -d "$W/product-feed/superconsole-radiod/src" ]; then
    printf 'CONFIG_GOLANG_EXTERNAL_BOOTSTRAP_ROOT="%s/go-bootstrap/go"\nCONFIG_GOLANG_BUILD_BOOTSTRAP=y\n' "$W" >> .config
fi
printf 'CONFIG_ALL_NONSHARED=n\n' >> .config
for p in $SC_PACKAGES; do echo "CONFIG_PACKAGE_$p=m" >> .config; done
make defconfig > /dev/null
cp .config "$A/sdk.config"
compiled_sources=" "
for p in $SC_PACKAGES; do
    # OpenWrt builds source packages, which may emit several binary APKs. Resolve
    # the selected binary through its native metadata (e.g. mipc-scan -> radiod),
    # rather than inventing an unavailable package/<binary>/compile target.
    mapfile -t sources < <(awk -v package="$p" '
        /^Source-Makefile:/ { source=$2 }
        /^Package:/ && $2 == package { print source }
    ' tmp/.packageinfo | sort -u)
    [ "${#sources[@]}" -eq 1 ] || { echo "ERROR: expected one source for $p"; exit 1; }
    source=${sources[0]%/Makefile}
    case "$source" in package/*) ;; *) echo "ERROR: invalid package source for $p"; exit 1 ;; esac
    case " $compiled_sources " in *" $source "*) echo "===== $p: source already built ====="; continue ;; esac
    echo "===== build $p ($source) ====="
    make -j"$SCBUILD_JOBS" "$source/compile" > "$A/$p.log" 2>&1 || {
        make -j1 V=s "$source/compile" >> "$A/$p.log" 2>&1 || { tail -80 "$A/$p.log"; exit 1; }; }
    gzip -9n "$A/$p.log"
    compiled_sources="$compiled_sources$source "
done

# Optional targeted native Go checks after the same pinned SDK builds radiod.
# Linux process groups and /proc are exercised here, rather than inferred from a Mac run.
if [ "${SC_RADIO_NATIVE_CHECK:-0}" = 1 ]; then
    mapfile -t native_gos < <(find "$SDK/staging_dir/hostpkg/lib" -maxdepth 3 \
      -path '*/go-[0-9]*/bin/go' -type f | sort)
    [ "${#native_gos[@]}" -eq 1 ] || { echo "ERROR: expected one versioned native SDK Go compiler"; exit 1; }
    GO=${native_gos[0]}
    "$GO" version > "$A/radio-native-checks.txt"
    GOPROXY=off GOTOOLCHAIN=local GOFLAGS=-mod=readonly CGO_ENABLED=0 GOOS=linux GOARCH=arm64 \
      GOCACHE="$W/go-native-test-cache" "$GO" -C "$W/product-feed/superconsole-radiod/src" \
      test -v -timeout 90s ./providers/t830 ./session/t830session ./session/qldatacall \
      >> "$A/radio-native-checks.txt" 2>&1 || { tail -60 "$A/radio-native-checks.txt"; exit 1; }
fi

# Owned T830 C workers use compile-only private ABI headers and source-controlled
# synthetic transports. This executes no vendor library and contacts no modem.
if [ "${SC_T830_HELPERS_CHECK:-0}" = 1 ]; then
    python3 -I "$D/feed/modem-runtime/superconsole-t830-helpers/tests/check.py" \
      --headers "$SC_PRIVATE_DIR/t830-abi/include" --work "$W/t830-helper-checks" \
      --artifacts "$A/t830-helper-checks"
fi

# Qualify this adapter in the SDK's pinned Lua5.1, using synthetic native I/O.
# The host interpreter is an existing OpenWrt build target, not another environment.
case " $SC_PACKAGES " in
  *" superconsole-indicators "*)
    make -j"$SCBUILD_JOBS" package/lua/host/compile > "$A/indicator-lua-host.log" 2>&1
    staging_dir/hostpkg/bin/lua "$P/product/superconsole/packages/tests/indicators.lua" \
      "$W/product-feed" > "$A/indicator-policy-tests.txt"
    ;;
esac

APK_TOOL=staging_dir/host/bin/apk
mkdir -p "$A/apks"
# Collect the explicitly selected native identities. A compiled SDK may contain
# other packages from an earlier job; they are not this publication's outputs.
# Nonshared platform packages may be emitted in the target repository rather
# than their feed directory. Require each selected package by native identity;
# a successful make target alone is not evidence that its APK was collected.
for p in $SC_PACKAGES; do
    version=$(awk -v package="$p" '/^Package:/ { current=$2 } /^Version:/ && current == package { print $2; exit }' tmp/.packageinfo)
    [ -n "$version" ] || { echo "ERROR: missing native version for $p"; exit 1; }
    # SDK rules.mk version_abbrev keeps the full source revision in DUMP
    # metadata but emits eight hex digits in date-based Git snapshot APKs.
    # Keep the date and package release exact, including on a reused SDK.
    if [[ $version =~ ^(0|[0-9]{4}\.[0-9]{2}\.[0-9]{2})~([0-9a-f]{8})[0-9a-f]{32}(-r[0-9]+)$ ]]; then
        version="${BASH_REMATCH[1]}~${BASH_REMATCH[2]}${BASH_REMATCH[3]}"
    fi
    echo "===== collect $p $version ====="
    matches=0
    while IFS= read -r f; do
        identity=$("$APK_TOOL" adbdump "$f" | sed -n 's/^  name: //p')
        [ "$identity" = "$p" ] || continue
        actual_version=$("$APK_TOOL" adbdump "$f" | sed -n 's/^  version: //p')
        if [ "$actual_version" != "$version" ]; then
            echo "Skipping $f: native version $actual_version, expected $version" >&2
            continue
        fi
        matches=$((matches + 1))
        cp "$f" "$A/apks/"
        "$APK_TOOL" adbdump "$f" > "$A/apks/$(basename "$f" .apk).adbdump.txt"
    done < <(find bin -type f -name "$p-*.apk" | sort)
    [ "$matches" -eq 1 ] || { echo "ERROR: expected one native APK for $p, found $matches" >&2; exit 1; }
done
( cd "$A/apks" && sha256sum ./*.apk > SHA256SUMS )
ls "$A/apks"/*.apk

# Each APK must be well formed and name its files; installation itself is the device's (its
# dependencies are the image's own packages, which this build does not have).
for f in "$A"/apks/*.apk; do "$APK_TOOL" adbdump "$f" | grep -q '^info:' || { echo "ERROR: malformed $f"; exit 1; }; done

# Validate the actual owned-worker payload, including its target loader and ELF imports.
if [ "${SC_T830_HELPERS_CHECK:-0}" = 1 ]; then
    mkdir -p "$W/t830-target-payload"
    "$APK_TOOL" extract --allow-untrusted --destination "$W/t830-target-payload" \
      "$A"/apks/superconsole-t830-helpers-*.apk
    readelfs=("$SDK"/staging_dir/toolchain-*/bin/aarch64-openwrt-linux-musl-readelf)
    loaders=("$SDK"/staging_dir/toolchain-*/lib/ld-musl-aarch64.so.1)
    [ "${#readelfs[@]}" -eq 1 ] && [ -x "${readelfs[0]}" ]
    [ "${#loaders[@]}" -eq 1 ] && [ -x "${loaders[0]}" ]
    python3 -I "$D/feed/modem-runtime/superconsole-t830-helpers/tests/check-target.py" \
      --payload "$W/t830-target-payload" --readelf "${readelfs[0]}" --loader "${loaders[0]}" \
      --report "$A/t830-target-checks.json"
fi

# Source patch backups are build inputs, not package payload.
case " $SC_PACKAGES " in
  *" firewall4 "*)
    "$APK_TOOL" adbdump "$A"/apks/firewall4-*.apk > "$W/firewall4-payload.txt"
    if grep -Eq '^[[:space:]]+name: .*\.orig$' "$W/firewall4-payload.txt"; then
        echo "ERROR: firewall4 APK contains patch backup files" >&2; exit 1
    fi
    ;;
esac

# Package-interface compatibility on actual APKs. External OS dependency fixtures
# prove solver/install behavior only; they do not claim full target runtime closure.
if [ "${SC_PRODUCT_PACKAGE_CHECK:-0}" = 1 ]; then
    ARCH_PACKAGES=$(sed -n 's/^CONFIG_TARGET_ARCH_PACKAGES="\(.*\)"/\1/p' .config)
    mkdir -p "$W/product-deps/files"
    for name in libc ucode ucode-mod-fs ucode-mod-socket ucode-mod-uloop ucode-mod-uci ucode-mod-ubus rpcd rpcd-mod-ucode luci-base; do
        "$APK_TOOL" mkpkg -I name:"$name" -I version:9999-r0 -I arch:"$ARCH_PACKAGES" \
          -I description:external-OS-install-fixture-only -I license:none -I origin:fixture \
          --files "$W/product-deps/files" -o "$W/product-deps/$name.apk"
    done
    R="$W/product-install-root"
    mkdir -p "$R"
    "$APK_TOOL" --root "$R" --initdb --usermode --no-scripts --arch "$ARCH_PACKAGES" \
      --allow-untrusted --no-network --no-cache add "$W"/product-deps/*.apk \
      "$A"/apks/superconsole-core-*.apk "$A"/apks/luci-app-superconsole-[0-9]*.apk \
      > "$A/product-install.txt" 2>&1
    cmp "$P/product/superconsole/core/rpc/superconsole.uc" "$R/usr/share/rpcd/ucode/superconsole.uc"
    python3 - "$P/product/superconsole/ui/htdocs" "$R/www" <<'PY'
from pathlib import Path
import sys
source, installed = map(Path, sys.argv[1:])
files = [p for p in source.rglob('*') if p.is_file()]
assert files
for p in files:
    assert p.read_bytes() == (installed / p.relative_to(source)).read_bytes(), p
print('PASS exact installed common UI payload')
PY
    # The real previous package lacks the new interface marker. It must not be
    # accepted merely because its numeric package version satisfies an old floor.
    R="$W/previous-core-root"
    mkdir -p "$R"
    "$APK_TOOL" --root "$R" --initdb --usermode --no-scripts --arch "$ARCH_PACKAGES" \
      --allow-untrusted --no-network --no-cache add "$W"/product-deps/*.apk \
      "$W/compatibility/core-r18.apk" > "$A/product-previous-core.txt" 2>&1
    if "$APK_TOOL" --root "$R" --usermode --no-scripts --arch "$ARCH_PACKAGES" \
      --allow-untrusted --no-network --no-cache add "$A"/apks/luci-app-superconsole-[0-9]*.apk \
      >> "$A/product-previous-core.txt" 2>&1; then
        echo 'ERROR: UI accepted a core without its required interface'; exit 1
    fi
    grep -q superconsole-core-api-v1 "$A/product-previous-core.txt"
    echo 'PASS actual current APK install and previous-core API refusal' > "$A/product-compatibility.txt"
fi

# Preserve the native radio package installation and target-musl simulator check
# from the original radio SDK recipe. Dependency fixtures prove packaging only.
if [ "${SC_RADIO_PACKAGE_CHECK:-0}" = 1 ]; then
# Install test into an empty root (a stub provides libc, which the target image supplies).
R="$W/install-root"; rm -rf "$R" "$W/stub"; mkdir -p "$R" "$W/stub/files"
ARCH_PACKAGES=$(sed -n 's/^CONFIG_TARGET_ARCH_PACKAGES="\(.*\)"/\1/p' .config)
"$APK_TOOL" mkpkg -I name:libc -I version:1-r0 -I arch:"$ARCH_PACKAGES" \
    -I description:stub -I license:none -I origin:stub --files "$W/stub/files" -o "$W/stub/libc-1-r0.apk"
# As OpenWrt's own rootfs install does: name the target package architecture and do
# not run maintainer scripts (the empty root has no shell; the device runs them).
"$APK_TOOL" --root "$R" --initdb --usermode --no-scripts --arch "$ARCH_PACKAGES" --allow-untrusted --no-network --no-cache add "$W/stub/libc-1-r0.apk" "$A"/apks/superconsole-radiod-*.apk "$A"/apks/superconsole-mipc-scan-*.apk \
    > "$A/install-test.log" 2>&1
"$APK_TOOL" --root "$R" info -v >> "$A/install-test.log" 2>&1
echo "install test passed: $(grep -c . "$A/install-test.log") lines"

# Smoke test: the installed engine runs natively here and answers in contract v3.
if [ -x "$R/usr/sbin/superconsole-radiod" ]; then
    printf '{"schema":1,"provider":"simulator"}\n' > "$W/device.json"
    file "$R/usr/sbin/superconsole-radiod" > "$A/radiod-file.txt"
    # The binary is linked against the target musl; run it through the SDK's musl loader,
    # since this build host is glibc-based.
    LDSO=$(ls staging_dir/toolchain-*/lib/ld-musl-aarch64.so.1)
    LIBS=$(dirname "$LDSO"):$(dirname "$LDSO")/../usr/lib
    run_radiod() { SUPERCONSOLE_DEVICE_PROFILE="$W/device.json" "$LDSO" --library-path "$LIBS" "$R/usr/sbin/superconsole-radiod" "$@"; }
    run_radiod status > "$A/radiod-simulator-status.json"
    run_radiod capabilities > "$A/radiod-simulator-capabilities.json"
    python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); assert r["ok"] and r["version"]==3 and r["provider"]=="simulator"' \
        "$A/radiod-simulator-status.json"
    # The engine's reply must pass the repository's own contract v3 schemas and rules.
    mkdir -p "$W/v3check"
    python3 -c 'import json,sys; json.dump(json.load(open(sys.argv[1]))["value"], open(sys.argv[2],"w"))' \
        "$A/radiod-simulator-status.json" "$W/v3check/radiod-status.json"
    python3 -I "$P/product/superconsole/api/tests/run.py" --provider-dir "$W/v3check" > "$A/radiod-contract-v3.txt"
    # An unknown provider must be refused.
    printf '{"schema":1,"provider":"not-a-provider"}\n' > "$W/bad.json"
    if SUPERCONSOLE_DEVICE_PROFILE="$W/bad.json" "$LDSO" --library-path "$LIBS" "$R/usr/sbin/superconsole-radiod" status 2> "$A/radiod-unknown-provider.txt"; then
        echo "ERROR: unknown provider accepted"; exit 1
    fi
    echo "smoke test passed: contract v3 $(tail -1 "$A/radiod-contract-v3.txt"); unknown provider refused"
fi
fi

# Exercise the packaged supervisor rather than only its source syntax. These
# fixtures create disposable Linux children; vendor executables are never run.
# Explicitly selected by the revised runtime profile; historical source inputs
# retain their existing build admission and are not labelled as passing this test.
if [ "${SC_RUNTIME_SUPERVISION_CHECK:-0}" = 1 ]; then
case " $SC_PACKAGES " in
  *" modem-runtime-rg500l "*)
    mkdir -p "$W/runtime-supervision" "$W/runtime-reference"
    "$APK_TOOL" extract --allow-untrusted --destination "$W/runtime-supervision" "$A"/apks/modem-runtime-rg500l-*.apk
    "$APK_TOOL" extract --allow-untrusted --destination "$W/runtime-reference" "$SC_PRIVATE_DIR/e5-radio-1-r5.apk"
    python3 -I "$P/distribution/openwrt/tests/test_runtime_supervision.py" \
      --helper "$W/runtime-supervision/usr/libexec/e5-radio/supervise.sh" \
      --run "$W/runtime-supervision/usr/libexec/e5-radio/run" > "$A/runtime-supervision-tests.txt"
    python3 -I - "$W/runtime-reference" "$W/runtime-supervision" > "$A/runtime-vendor-identity.txt" <<'PY'
from pathlib import Path
import sys
reference, candidate = map(Path, sys.argv[1:])
n = 0
for old in reference.rglob('*'):
    if old.is_file() and old.read_bytes()[:4] == b'\x7fELF':
        relative = old.relative_to(reference)
        assert (candidate / relative).read_bytes() == old.read_bytes(), relative
        n += 1
assert n == 48, n
print('PASS all48 admitted vendor ELF files preserved byte-for-byte; no vendor execution or hardware')
PY
    ;;
  *) echo "ERROR: runtime supervision check requires the selected RG500L runtime" >&2; exit 1 ;;
esac
fi
echo "===== APKS COMPLETE: $(ls "$A"/apks/*.apk | wc -l) packages ====="
