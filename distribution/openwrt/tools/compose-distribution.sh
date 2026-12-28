# Shared by the distribution build and the download update (sourced, bash). Composes the
# exact OpenWrt configuration of one device profile in tree $T from product source $P:
# stages the common and family targets, the distribution and product feeds, the Go
# bootstrap seed, composes fragments, runs defconfig and the Kconfig/selection gates.
# Inputs: P D T A SC_DEVICE_PROFILE GO_BOOTSTRAP_FILE GO_BOOTSTRAP_SHA256.
# The SuperConsole product feed in directory $1, composed exactly as images carry it: the
# package Makefiles with their sources, the heritage layer and T750 backend checked against
# their PROVENANCE.json, the UI, the verified theme and (where present) the private engine
# inputs. $2 is LuCI's LICENSE (Apache-2.0 text the theme ships). Shared by the distribution
# build and the native APK build, so an application-only APK is the image's package.

compose_firewall4() {
# The SDK and firmware use the same upstream package patch and native APK identity.
for patchfile in "$D"/patches/firewall4/*.patch; do
	patch --batch --fuzz=0 -d "$T" -p1 < "$patchfile" || return 1
done
}

# Recreate the family directory before this step so successive profiles in
# the download job cannot inherit a previous kernel selection.
stage_kernel_release() {
local release details destination
release=$(python3 -I - "$P/$DEV_KERNEL_COHORT_MANIFEST" "$DEV_KERNEL_COHORT" "$DEV_TARGET" "$SC_DEVICE_PROFILE" <<'PYTHON'
from pathlib import Path
import json, re, sys
manifest, cohort, target, profile = sys.argv[1:]
m = json.loads(Path(manifest).read_text())
if (m['cohort-id'], m['profile']['soc'], m['profile']['device']) != (cohort, target, Path(profile).parent.name):
    raise SystemExit('kernel cohort does not match the distribution profile')
release = m['kernel-release']
if not (target == 'mt6890' and release == '6.12.112'):
    if target not in ('mt6890', 'mt6990') or not re.fullmatch(r'6\.18\.44-sc-' + target + r'\.[1-9][0-9]*', release):
        raise SystemExit('unsupported kernel release')
    print(release)
PYTHON
) || return 1
[ -n "$release" ] || return 0
details="$D/targets/common/kernel-6.18"
destination="$T/target/linux/generic/kernel-6.18"
if [ -e "$destination" ]; then
  cmp -s "$details" "$destination" || { echo "ERROR: kernel details conflict: $destination"; return 1; }
else
  cp "$details" "$destination" || return 1
fi
# The distribution recipe exports the verified full module release (PR94).
[ "$DEV_TARGET" = mt6990 ] || printf 'KERNEL_PATCHVER:=6.18\n' > "$T/target/linux/$DEV_TARGET/kernel-series.mk"
}

compose_distribution() {
local settings
settings=$(python3 -I - "$P/$SC_DEVICE_PROFILE" <<'PY'
from pathlib import Path
import shlex, sys, tomllib
d = tomllib.load(open(sys.argv[1], 'rb'))
for k in ('target', 'subtarget', 'openwrt_device', 'package_arch', 'kernel_cohort', 'kernel_cohort_manifest'):
    print(f'DEV_{k.upper()}={shlex.quote(d[k])}')
print('DEV_FEATURES=' + shlex.quote(' '.join(d['features'])))
print('DEV_KFEATURES=' + shlex.quote(','.join(d['kernel_features'])))
print('DEV_MODEM_RUNTIME=' + shlex.quote(d.get('modem_runtime', '')))
if d['board_overlay'] != 'devices/' + Path(sys.argv[1]).parent.name + '/base-files':
    raise SystemExit('wrong board overlay')
print('DEV_OVERLAY=' + shlex.quote(d['board_overlay']))
packages = ([d['device_package']] if d.get('device_package') else []) + d.get('board_packages', [])
print('DEV_DEVICE_PACKAGES=' + shlex.quote(' '.join(packages)))
PY
) || return 1
eval "$settings"
rm -rf "$T/target/linux/$DEV_TARGET" "$T/target/linux/superconsole-common"
cp -R "$D/targets/common" "$T/target/linux/superconsole-common"
cp -R "$D/targets/$DEV_TARGET" "$T/target/linux/$DEV_TARGET"
board_mk="$P/${DEV_OVERLAY%/*}/image.mk"
grep -Fxq "TARGET_DEVICES += $DEV_OPENWRT_DEVICE" "$board_mk" || { echo "Wrong OpenWrt image profile"; return 1; }
cp "$board_mk" "$T/target/linux/$DEV_TARGET/image/board.mk" || return 1
mkdir -p "$T/target/linux/$DEV_TARGET/base-files"
cp -R "$P/$DEV_OVERLAY/." "$T/target/linux/$DEV_TARGET/base-files/" || return 1
test ! -e "$T/target/linux/superconsole-common/Makefile"
stage_kernel_release || return 1
cd "$T"
FEED=/work/product-feed
source "$P/product/superconsole/packages/compose-feed.sh"
# Feed metadata is enough for native dependency/config resolution. Stage only
# the application sources selected by OpenWrt after defconfig, not every modem.
compose_product_feed "$FEED" "$T/feeds/luci/LICENSE" "" || return 1
# Native package content, rather than normalized image mtimes, identifies LuCI assets.
for patchfile in "$D"/patches/luci/*.patch; do
	patch --batch --fuzz=0 -d "$T/feeds/luci" -p1 < "$patchfile" || return 1
done
# Native dnsmasq remains the single owner of LAN DHCP pools and the lease store.
compose_firewall4 || return 1
for patchfile in "$D"/patches/dnsmasq/*.patch; do
	patch --batch --fuzz=0 -d "$T" -p1 < "$patchfile" || return 1
done
# Ordinary pinned-source patches keep cohort module paths and optional upstream
# UAPI header selection in the common distribution, not per-device text edits.
for patchset in kernel toolchain; do
  for patchfile in "$D/patches/$patchset/"*.patch; do
    patch --batch --fuzz=0 -d "$T" -p1 < "$patchfile" || return 1
  done
done
# Reproducible LuCI versions. luci.mk names each LuCI package from `git log` of its
# directory, or, without git, from the newest file mtime there, which the build itself
# changes. The pinned snapshot carries the luci feed without .git, so give it the form
# luci.mk expects: one commit of exactly the pinned files, dated SOURCE_DATE_EPOCH, on the
# release branch, naming the upstream commit feeds.conf pins. Untracked build outputs do
# not affect `git log`.
if [ -n "${SOURCE_DATE_EPOCH:-}" ] && [ -d feeds/luci ] && [ ! -e feeds/luci/.git ]; then
  LUCI_PIN=$(sed -n 's/^src-git luci [^^]*\^\([0-9a-f]*\)$/\1/p' feeds.conf.default feeds.conf 2>/dev/null | head -1)
  ( cd feeds/luci && git init -q -b openwrt-25.12 && git add -A \
    && GIT_AUTHOR_DATE="@$SOURCE_DATE_EPOCH +0000" GIT_COMMITTER_DATE="@$SOURCE_DATE_EPOCH +0000" \
       git -c user.name='OpenWrt feed snapshot' -c user.email='snapshot@invalid' -c commit.gpgsign=false \
       commit -q -m "luci ${LUCI_PIN:-unknown} (pinned snapshot)" ) \
    || { echo "ERROR: could not record the luci feed snapshot"; return 1; }
  echo "luci feed snapshot recorded: $(git -C feeds/luci log -1 --format='%h %ct %s')"
fi
grep -q '^src-link superconsole_dist ' feeds.conf 2>/dev/null || echo "src-link superconsole_dist $D/feed" >> feeds.conf
grep -q '^src-link superconsole ' feeds.conf || echo "src-link superconsole $FEED" >> feeds.conf
./scripts/feeds update superconsole_dist superconsole > "$A/feeds-update.log" 2>&1
./scripts/feeds install -p superconsole_dist -a > "$A/feeds-install.log" 2>&1
./scripts/feeds install -p superconsole -a >> "$A/feeds-install.log" 2>&1
printf 'CONFIG_TARGET_%s=y\nCONFIG_TARGET_%s_%s=y\nCONFIG_TARGET_%s_%s_DEVICE_%s=y\nCONFIG_IB=y\n' \
  "$DEV_TARGET" "$DEV_TARGET" "$DEV_SUBTARGET" "$DEV_TARGET" "$DEV_SUBTARGET" "$DEV_OPENWRT_DEVICE" > /work/target.config
printf 'CONFIG_GOLANG_EXTERNAL_BOOTSTRAP_ROOT="/work/go-bootstrap/go"\nCONFIG_GOLANG_BUILD_BOOTSTRAP=y\n' >> /work/target.config
for pkg in $DEV_DEVICE_PACKAGES; do printf 'CONFIG_PACKAGE_%s=y\n' "$pkg" >> /work/target.config; done
FRAGS="/work/target.config $D/common-config/base.config $D/common-config/luci.config"
for f in $DEV_FEATURES; do FRAGS="$FRAGS $D/feature-config/$f.config"; done
if [ -n "$DEV_MODEM_RUNTIME" ]; then
  printf 'CONFIG_PACKAGE_%s=y\n' "$DEV_MODEM_RUNTIME" > /work/runtime.config; FRAGS="$FRAGS /work/runtime.config"
fi
python3 -I "$D/tools/compose-config.py" $FRAGS --output .config
make defconfig > "$A/defconfig.log" 2>&1 || { tail -60 "$A/defconfig.log"; return 1; }
python3 -I "$D/tools/check-kconfig-diagnostics.py" "$A/defconfig.log" .config > "$A/defconfig-diagnostics.json" \
  || { cat "$A/defconfig-diagnostics.json"; return 1; }
python3 -I "$D/tools/compose-config.py" $FRAGS --check .config > "$A/required-selections.txt"
local arch
arch=$(sed -n 's/^CONFIG_TARGET_ARCH_PACKAGES="\(.*\)"/\1/p' .config)
[ "$arch" = "$DEV_PACKAGE_ARCH" ] || { echo "package arch $arch != $DEV_PACKAGE_ARCH"; return 1; }
# Owner boundary: OpenWrt's out-of-tree wireless stack never sits beside a cohort's.
if grep -E '^CONFIG_PACKAGE_kmod-(cfg80211|mac80211|mt76[a-z0-9-]*|mt79[a-z0-9-]*|mt7915[a-z0-9-]*)=[ym]' .config > "$A/refused-kmods.txt"; then
  echo "ERROR: out-of-tree wireless kernel packages selected:"; cat "$A/refused-kmods.txt"; return 1
fi
# Use resolved dependencies, including packages selected through a profile.
if grep -Eq '^CONFIG_PACKAGE_superconsole-(radiod|mipc-scan)=[ym]$' .config; then
  : "${GO_BOOTSTRAP_FILE:?}" "${GO_BOOTSTRAP_SHA256:?}"
  echo "$GO_BOOTSTRAP_SHA256  dl/$GO_BOOTSTRAP_FILE" | sha256sum -c -
  rm -rf /work/go-bootstrap && mkdir -p /work/go-bootstrap && tar -C /work/go-bootstrap -xzf "dl/$GO_BOOTSTRAP_FILE"
fi
selected_product_packages=$(sed -n 's/^CONFIG_PACKAGE_\([^=]*\)=[ym]$/\1/p' .config)
compose_product_feed "$FEED" "$T/feeds/luci/LICENSE" "$selected_product_packages" || return 1
cp .config "$A/openwrt.config"
./scripts/diffconfig.sh > "$A/openwrt.diffconfig"
}
