#!/bin/bash
# Fetch and verify the pinned OpenWrt release, its feeds and every source download.
# The only scbuild recipe with network access (build kind "fetch"). Its artifacts
# become offline CAS inputs for the SDK and package builds.
set -euo pipefail
umask 022

: "${OPENWRT_TAG:?}" "${OPENWRT_TAG_OBJECT:?}" "${OPENWRT_COMMIT:?}" "${OPENWRT_REMOTE:?}"
: "${KEYRING_REMOTE:?}" "${KEYRING_COMMIT:?}" "${OPENWRT_TARGET:?}" "${OPENWRT_SUBTARGET:?}"
: "${GO_BOOTSTRAP_URL:?}" "${GO_BOOTSTRAP_FILE:?}" "${GO_BOOTSTRAP_SHA256:?}"
W=/work
A="$SCBUILD_ARTIFACTS"
export HOME=/tmp GIT_TERMINAL_PROMPT=0 TZ=UTC LC_ALL=C

echo "===== OPENWRT FETCH: $OPENWRT_TAG ====="
test "$(id -u)" != 0 || { echo "ERROR: must not run as root"; exit 1; }
rm -rf "$W/openwrt" "$W/keyring" "$W/gnupg"

# 1. Release source at the pinned tag object and commit.
git clone --quiet --no-checkout "$OPENWRT_REMOTE" "$W/openwrt"
cd "$W/openwrt"
got_tag=$(git rev-parse "refs/tags/$OPENWRT_TAG")
got_commit=$(git rev-parse "$OPENWRT_TAG^{commit}")
test "$got_tag" = "$OPENWRT_TAG_OBJECT" || { echo "ERROR: tag object $got_tag != $OPENWRT_TAG_OBJECT"; exit 1; }
test "$got_commit" = "$OPENWRT_COMMIT" || { echo "ERROR: commit $got_commit != $OPENWRT_COMMIT"; exit 1; }
git checkout --quiet --detach "$OPENWRT_COMMIT"
COMMIT_EPOCH=$(git show -s --format=%ct "$OPENWRT_COMMIT")

# 2. Tag signature against the pinned OpenWrt keyring.
git clone --quiet "$KEYRING_REMOTE" "$W/keyring"
git -C "$W/keyring" checkout --quiet --detach "$KEYRING_COMMIT"
test "$(git -C "$W/keyring" rev-parse HEAD)" = "$KEYRING_COMMIT"
mkdir -m 700 "$W/gnupg"
export GNUPGHOME="$W/gnupg"
gpg --batch --quiet --import "$W"/keyring/gpg/*.asc 2>/dev/null || true
if git cat-file -p "$OPENWRT_TAG_OBJECT" | grep -q -- '-----BEGIN PGP SIGNATURE-----'; then
    if git verify-tag --raw "$OPENWRT_TAG" 2> "$A/tag-verify.txt"; then
        TAG_SIGNATURE=verified
    else
        echo "ERROR: tag signature present but not verified by the pinned keyring"
        cat "$A/tag-verify.txt"
        exit 1
    fi
else
    TAG_SIGNATURE=unsigned
    echo "tag $OPENWRT_TAG carries no signature; provenance is the pinned tag object and commit" > "$A/tag-verify.txt"
fi
echo "tag signature: $TAG_SIGNATURE"

# 3. Feeds at the commits pinned by the release's feeds.conf.default.
cp feeds.conf.default feeds.conf
./scripts/feeds update -a > "$A/feeds-update.log" 2>&1
python3 - "$A/feeds.json" <<'PY'
import json, re, subprocess, sys
feeds = []
for line in open("feeds.conf.default"):
    m = re.match(r"src-git(?:-full)?\s+(\S+)\s+(\S+?)(?:\^([0-9a-f]{40}))?\s*$", line.strip())
    if not m:
        continue
    name, url, pin = m.groups()
    head = subprocess.run(["git", "-C", "feeds/" + name, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    if pin and head != pin:
        sys.exit("feed %s at %s, pinned %s" % (name, head, pin))
    if not pin:
        sys.exit("feed %s is not pinned to a commit in feeds.conf.default" % name)
    feeds.append({"name": name, "url": url, "commit": head})
json.dump(feeds, open(sys.argv[1], "w"), indent=1)
print("feeds pinned and verified:", ", ".join(f["name"] + "@" + f["commit"][:12] for f in feeds))
PY
./scripts/feeds install -a > "$A/feeds-install.log" 2>&1

# 3b. Persistent download cache: the previous verified dl snapshot (a CAS input), so
#     OpenWrt's native downloader fetches only what is missing. Each source's PKG_HASH
#     is re-checked when the build uses it.
mkdir -p dl
if [ -d /work/cache/dl ]; then
    cp -a /work/cache/dl/. dl/
    echo "download cache: $(ls dl | wc -l) files from the previous snapshot"
fi

# 4. Go bootstrap seed. OpenWrt's go1.4 step cannot build on arm64 hosts; the feed's
#    supported alternative is GOLANG_EXTERNAL_BOOTSTRAP_ROOT, which skips only that step
#    (1.17 -> 1.20 -> 1.22 -> 1.26 are still built from hash-pinned source). The seed is
#    the official go.dev binary, checked against its published SHA-256.
[ -s "dl/$GO_BOOTSTRAP_FILE" ] || wget -q -O "dl/$GO_BOOTSTRAP_FILE" "$GO_BOOTSTRAP_URL"
echo "$GO_BOOTSTRAP_SHA256  dl/$GO_BOOTSTRAP_FILE" | sha256sum -c -
rm -rf /work/go-bootstrap && mkdir -p /work/go-bootstrap
tar -C /work/go-bootstrap -xzf "dl/$GO_BOOTSTRAP_FILE"
/work/go-bootstrap/go/bin/go version

# 5. Configuration: SDK for the target, plus the Go toolchain package so its sources
#    (and bootstrap chain) are downloaded and hash-verified now.
cat > .config <<EOF
CONFIG_TARGET_${OPENWRT_TARGET}=y
CONFIG_TARGET_${OPENWRT_TARGET}_${OPENWRT_SUBTARGET}=y
CONFIG_SDK=y
CONFIG_BUILD_ALL_HOST_TOOLS=y
CONFIG_PACKAGE_golang1.26=m
CONFIG_GOLANG_EXTERNAL_BOOTSTRAP_ROOT="/work/go-bootstrap/go"
CONFIG_GOLANG_BUILD_BOOTSTRAP=y
EOF
# Distribution selections (FETCH_FRAGMENTS, relative to the product source) are added as
# module selections so that OpenWrt's native `make download` fetches and verifies their
# sources. Packages the reference target does not have are dropped by defconfig.
for f in ${FETCH_FRAGMENTS:-}; do
    grep -E '^CONFIG_PACKAGE_[^=]+=[ym]$' "/work/product/src/$f" | sed 's/=y$/=m/' >> .config
done
make defconfig > "$A/defconfig.log" 2>&1
cp .config "$A/openwrt.config"

# 6. Every source download; OpenWrt checks each file against its PKG_HASH.
make download -j8 V=s > "$A/download.log" 2>&1 || { tail -50 "$A/download.log"; exit 1; }
# Host tools and toolchain parts are included conditionally (e.g. liblzo only with
# BUILD_ALL_HOST_TOOLS), so download every one explicitly. Strict: any failure stops.
: > "$A/download-skipped.txt"
: > "$A/download-failed-optional.txt"
# One make -k per tier (make parses package metadata once); outcomes parsed from its log.
fetch_tier() {  # $1 = strict|optional, $2.. = component dirs
    local tier=$1; shift
    local targets=() d
    for d in "$@"; do targets+=("${d%/}/download"); done
    make -k -j8 V=s "${targets[@]}" > "$W/tier-$tier.log" 2>&1 || true
    cat "$W/tier-$tier.log" >> "$A/download.log"
    grep -o "No rule to make target '[^']*/download'" "$W/tier-$tier.log" | sed "s/.*'\(.*\)\/download'/\1: not part of this configuration/" >> "$A/download-skipped.txt" || true
    grep -E "ERROR: (tools|toolchain|package)/[^ ]* failed to build" "$W/tier-$tier.log" | sed 's/^ *//' | sort -u > "$W/tier-$tier.failed" || true
    if [ -s "$W/tier-$tier.failed" ]; then
        if [ "$tier" = strict ]; then
            echo "ERROR: strict downloads failed:"; cat "$W/tier-$tier.failed"; exit 1
        fi
        cat "$W/tier-$tier.failed" >> "$A/download-failed-optional.txt"
    fi
}
mapfile -t STRICT < <(for d in tools/*/ toolchain/*/; do [ -f "$d/Makefile" ] && echo "$d"; done)
fetch_tier strict "${STRICT[@]}"
# Base packages, best effort: catches host-build dependencies (e.g. lua for the host) that
# make download misses. A failure here is recorded; the offline SDK build decides whether
# it mattered.
mapfile -t OPTIONAL < <(find package -mindepth 2 -maxdepth 4 -name Makefile -not -path 'package/feeds/*' -printf '%h/\n' | sort)
fetch_tier optional "${OPTIONAL[@]}"
echo "components not in this configuration: $(wc -l < "$A/download-skipped.txt"); optional download failures: $(wc -l < "$A/download-failed-optional.txt")"
# The Go host toolchain is a build dependency, not a selected package: fetch its whole
# bootstrap chain explicitly (go1.4 -> 1.17 -> 1.20 -> 1.22 -> default), hash-checked.
make package/feeds/packages/golang-bootstrap/download package/feeds/packages/golang1.26/download V=s \
    >> "$A/download.log" 2>&1 || { tail -50 "$A/download.log"; exit 1; }
grep -q '^CONFIG_GOLANG_EXTERNAL_BOOTSTRAP_ROOT="/work/go-bootstrap/go"' .config
for f in go1.17.13.src.tar.gz go1.20.14.src.tar.gz go1.22.12.src.tar.gz; do
    test -s "dl/$f" || { echo "ERROR: Go bootstrap source $f missing"; exit 1; }
done
ls dl/go1.26.*.src.tar.gz > /dev/null || { echo "ERROR: Go 1.26 source missing"; exit 1; }
# No post-hoc deletion: download.pl moves a file into dl/ only after its hash matched
# (a mismatch deletes the temporary .dl file), and the build re-checks every source
# hash on use (check_download_integrity). "Hash mismatch" log lines with an empty
# result are intermediate attempts that a mirror then satisfied.
find dl -type f -size -1c -print | grep . && { echo "ERROR: empty download"; exit 1; } || true
( cd dl && find . -type f | LC_ALL=C sort | xargs -d '\n' sha256sum ) > "$A/dl.SHA256SUMS"

# 7. Deterministic archives.
cd "$W"
TAROPTS=(--sort=name --mtime="@$COMMIT_EPOCH" --owner=0 --group=0 --numeric-owner
         --pax-option=exthdr.name=%d/PaxHeaders/%f,delete=atime,delete=ctime)
tar "${TAROPTS[@]}" --exclude=.git --exclude=openwrt/dl --exclude=openwrt/tmp --zstd \
    -cf "$A/openwrt-$OPENWRT_TAG-tree.tar.zst" openwrt
tar "${TAROPTS[@]}" --zstd -cf "$A/openwrt-$OPENWRT_TAG-dl.tar.zst" -C openwrt dl
python3 - "$A" <<PY
import json, sys
a = sys.argv[1]
lock = {"schema": 1, "tag": "$OPENWRT_TAG", "tag_object": "$OPENWRT_TAG_OBJECT", "commit": "$OPENWRT_COMMIT",
        "remote": "$OPENWRT_REMOTE", "tag_signature": "$TAG_SIGNATURE",
        "keyring": {"remote": "$KEYRING_REMOTE", "commit": "$KEYRING_COMMIT"},
        "target": "$OPENWRT_TARGET/$OPENWRT_SUBTARGET", "commit_epoch": $COMMIT_EPOCH,
        "feeds": json.load(open(a + "/feeds.json")),
        "downloads": len(open(a + "/dl.SHA256SUMS").read().splitlines())}
json.dump(lock, open(a + "/sources.lock.json", "w"), indent=1, sort_keys=True)
PY
rm -f "$A/feeds.json"
echo "===== FETCH COMPLETE: $(wc -l < "$A/dl.SHA256SUMS") downloads ====="
