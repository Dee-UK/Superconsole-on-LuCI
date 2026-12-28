#!/bin/bash
# Update the verified download snapshot for the effective configurations of the named
# device profiles (B-BLD-11). Starts from the verified tree snapshot and the previous dl
# snapshot (no re-clone); one native parallel `make download` per profile covering the
# configuration and its build/host dependency closure from OpenWrt's metadata. Only those
# sources are fetched; download.pl verifies every PKG_HASH. The result is a new immutable
# dl snapshot. Network: this is the profile's 'fetch' kind.
set -euo pipefail
umask 022
A="$SCBUILD_ARTIFACTS"
P=/work/product/src
D="$P/distribution/openwrt"
T=/work/tree/openwrt
: "${SC_DEVICE_PROFILES:?}" "${SOURCE_DATE_EPOCH:?}"
export HOME=/tmp LC_ALL=C TZ=UTC SOURCE_DATE_EPOCH
test "$(id -u)" != 0
python3 -I "$D/tools/check-locks.py" --root "$P" --tree "$T" > "$A/locks.json"
mkdir -p "$T/dl" && cp -a /work/cache/dl/. "$T/dl/"
before=$(ls "$T/dl" | wc -l)
echo "download cache: $before verified files"
source "$D/tools/compose-distribution.sh"
: > "$A/closure.txt"
for SC_DEVICE_PROFILE in $SC_DEVICE_PROFILES; do
  echo "===== $SC_DEVICE_PROFILE ====="
  compose_distribution
  cp .config "$A/$(basename "$(dirname "$SC_DEVICE_PROFILE")").config"
  # The build/host closure from OpenWrt's metadata: select one package per closure dir
  # (download configuration only, as modules) so one native make download covers it.
  python3 -I "$D/tools/download-closure.py" "$T" > /work/closure.tsv
  cut -f1 /work/closure.tsv >> "$A/closure.txt"
  awk -F'\t' '$2 != "" {print "CONFIG_PACKAGE_" $2 "=m"}' /work/closure.tsv | while read -r l; do
    grep -q "^${l%=m}=[ym]$" .config || echo "$l" >> .config; done
  make defconfig > "$A/defconfig-download.log" 2>&1
  make -j8 download > "$A/download.log" 2>&1 || { tail -40 "$A/download.log"; exit 1; }
  # Dirs without a selectable package (rare) are named explicitly, in one invocation.
  goals=$(awk -F'\t' '$2 == "" {print "package/" $1 "/download"}' /work/closure.tsv)
  [ -z "$goals" ] || make -j8 $goals >> "$A/download.log" 2>&1 || { tail -40 "$A/download.log"; exit 1; }
  echo "closure: $(wc -l < /work/closure.tsv) dirs, $(echo "$goals" | grep -c . || true) named explicitly"
  cd /work
done
sort -u -o "$A/closure.txt" "$A/closure.txt"
find "$T/dl" -type f -size -1c -print | grep . && { echo "ERROR: empty download"; exit 1; } || true
( cd "$T/dl" && find . -type f | LC_ALL=C sort | xargs -d '\n' sha256sum ) > "$A/dl.SHA256SUMS"
tar --sort=name --mtime="@$SOURCE_DATE_EPOCH" --owner=0 --group=0 --numeric-owner \
    --pax-option=exthdr.name=%d/PaxHeaders/%f,delete=atime,delete=ctime --zstd -cf "$A/openwrt-v25.12.6-dl.tar.zst" -C "$T" dl
echo "===== DL UPDATE COMPLETE: $before -> $(wc -l < "$A/dl.SHA256SUMS") files, closure $(wc -l < "$A/closure.txt") package dirs ====="
