#!/bin/bash
# Build the common OpenWrt distribution for one device profile (ADR-0015): full native
# target build of the SoC-family target, consuming one admitted SC-KERNEL cohort through
# the common prebuilt-kernel stage. Offline: tree and dl snapshots, product source and
# the cohort are CAS inputs. Produces the root filesystem, packages, ImageBuilder and an
# image manifest; when the cohort permits firmware assembly, also the unsigned board
# container and its offline admission. No signing, no device access.
set -euo pipefail
umask 022
A="$SCBUILD_ARTIFACTS"
P=/work/product/src
# Existing runtime-image provenance is mandatory; refuse before expensive work.
python3 -I - "$P/SOURCE_COMMIT" <<'PYSOURCE'
from pathlib import Path
import re,sys
p=Path(sys.argv[1])
if p.is_symlink() or not p.is_file() or not re.fullmatch('[0-9a-f]{40}\n?',p.read_text()):
    raise SystemExit('ERROR: immutable product input requires a valid SOURCE_COMMIT')
PYSOURCE
D="$P/distribution/openwrt"
T=/work/tree/openwrt
COHORT=/work/kernel/cohort
: "${SC_DEVICE_PROFILE:?}" "${SOURCE_DATE_EPOCH:?}"
export HOME=/tmp LC_ALL=C TZ=UTC SOURCE_DATE_EPOCH
test "$(id -u)" != 0 || { echo "ERROR: must not run as root"; exit 1; }

source "$D/tools/compose-distribution.sh"
settings=$(python3 -I - "$P/$SC_DEVICE_PROFILE" <<'PY'
import shlex, sys, tomllib
d = tomllib.load(open(sys.argv[1], 'rb'))
for k in ('target', 'openwrt_device', 'kernel_cohort', 'kernel_cohort_manifest'):
    print(f'DEV_{k.upper()}={shlex.quote(d[k])}')
print('DEV_FEATURES=' + shlex.quote(' '.join(d['features'])))
print('DEV_QUALIFICATION_TARGET=' + shlex.quote(d.get('qualification_target', 'release')))
print('DEV_KFEATURES=' + shlex.quote(','.join(d['kernel_features'])))
print('DEV_KERNEL_LOCK=' + shlex.quote(d.get('kernel_lock', '')))
PY
)
eval "$settings"
echo "===== $SC_DEVICE_PROFILE: $DEV_TARGET/$DEV_OPENWRT_DEVICE, features: $DEV_FEATURES ====="

python3 -I "$D/tools/check-locks.py" --root "$P" --tree "$T" > "$A/locks.json"
# A frozen kernel lock (ADR-0020) fixes the cohort, its manifest and the kernel-input
# verifier source; the source snapshot carries that verifier at kernel-verifier/<commit>.
KV="$P/platform/kernel/common/tools"
if [ -n "$DEV_KERNEL_LOCK" ]; then
  KV=$(python3 -I - "$P" "$DEV_KERNEL_LOCK" "$DEV_KERNEL_COHORT" "$DEV_KERNEL_COHORT_MANIFEST" "$DEV_QUALIFICATION_TARGET" "$COHORT" <<'PY'
import hashlib, json, sys
from pathlib import Path
p, lock, cohort, manifest, target, art = sys.argv[1:]
l = json.loads((Path(p) / lock).read_text())
h = lambda f: hashlib.sha256(Path(f).read_bytes()).hexdigest()
want = {'cohort-id': cohort, 'manifest': manifest, 'qualification-target': target, 'status': 'frozen'}
bad = {k: (l.get(k), v) for k, v in want.items() if l.get(k) != v}
if h(Path(p) / manifest) != l['manifest-sha256']: bad['manifest-sha256'] = 'differs'
if h(Path(art) / 'Image.gz') != l['kernel-image-sha256']: bad['kernel-image-sha256'] = 'differs'
if h(Path(art) / 'kernel.notes') != l['runtime-kernel-notes-sha256']: bad['runtime-kernel-notes-sha256'] = 'differs'
kv = Path(p) / 'kernel-verifier' / l['verifier-source-commit'] / 'platform/kernel/common/tools'
if not (kv / 'verify-artifacts.py').is_file(): bad['verifier-source'] = str(kv)
if bad: sys.exit(f'ERROR: kernel lock {lock} not satisfied: {bad}')
print(kv)
PY
)
  echo "kernel lock $DEV_KERNEL_LOCK satisfied; kernel-input verifier from ${KV#$P/}"
fi
# Producer contract first (SC-KERNEL verifier, manifest in the product source), then the
# distribution's own requirements. This build packages modules only; the board container
# stage alone asks for --firmware-assembly.
python3 -I "$KV/verify-artifacts.py" "$P/$DEV_KERNEL_COHORT_MANIFEST" "$COHORT" > "$A/kernel-cohort-verify.json" \
  || { cat "$A/kernel-cohort-verify.json"; exit 1; }
# OpenWrt uses the upstream version for package names and the admitted
# kernel release for module paths. Keep the latter pinned in one place.
SC_KERNEL_UNAME_VERSION=$(python3 -I - "$P/$DEV_KERNEL_COHORT_MANIFEST" "$DEV_KERNEL_COHORT" <<'PY'
import json, sys
m = json.load(open(sys.argv[1]))
assert m['cohort-id'] == sys.argv[2], (m['cohort-id'], sys.argv[2])
print(m['kernel-release'])
PY
)
export SC_KERNEL_UNAME_VERSION
python3 -I "$D/tools/check-kernel-cohort.py" "$COHORT" --features "$DEV_KFEATURES" > "$A/kernel-cohort-admission.json" \
  || { cat "$A/kernel-cohort-admission.json"; exit 1; }
# A development root is consumed by a separate trial job. Never emit an
# admitted firmware container or change the profile's qualification target here.
if [ "${SC_DEVELOPMENT_ROOTFS:-0}" = 1 ]; then
  SC_FIRMWARE_ASSEMBLY=0
  SC_BOOT_DTIMG=
  echo "Development root only. No release admission requested." > "$A/firmware-assembly-verify.txt"
elif python3 -I "$KV/verify-artifacts.py" "$P/$DEV_KERNEL_COHORT_MANIFEST" "$COHORT" \
     --firmware-assembly --qualification-target "$DEV_QUALIFICATION_TARGET" > "$A/firmware-assembly-verify.txt" 2>&1; then
  SC_FIRMWARE_ASSEMBLY=1
  # Bind container names and limits to the admitted profile, including frozen
  # profiles which annotated the image_contract path with a trailing comment.
  settings=$(python3 -I - "$P" "$SC_DEVICE_PROFILE" <<'PY'
from pathlib import Path
import re, shlex, sys, tomllib
profile = Path(sys.argv[2])
d = tomllib.loads((Path(sys.argv[1]) / profile).read_text())
contract = Path(d['image_contract'].split()[0])
if contract != profile.with_name('image.toml'):
    raise SystemExit('wrong board image contract')
path = Path(sys.argv[1]) / contract
c = tomllib.loads(path.read_text())
b, r = c['boot'], c['root']
if c['schema'] != 1 or c['device'] != profile.parent.name or b['header']['board'] != d['target']:
    raise SystemExit('image contract does not match distribution')
kind = r.get('medium', 'nand-ubi' if 'mtd_name' in r else None)
if kind == 'nand-ubi' and 'storage-nand-ubi' in d['features']:
    root, size, ext = r['mtd_name'], r['size'], '.ubi'
    for key, field in dict(UBI_PEB='erase_block', PAGESIZE='page', ROOT_STATIC_ALIGN='static_alignment',
                           ROOT_MAX_BYTES='max_root_bytes', UBI_BAD_PEB_RESERVE='ubi_bad_peb_reserve',
                           UBI_INTERNAL_PEBS='ubi_internal_pebs').items():
        print(f'export SC_{key}={int(r[field])}')
elif kind == 'emmc-gpt' and 'storage-emmc' in d['features']:
    root, size, ext = r['partition'], r['partition_bytes'], '.img'
else:
    raise SystemExit('root medium does not match distribution')
if not re.fullmatch('boot_[ab]', b['partition']) or root != 'rootfs_' + b['partition'][-1]:
    raise SystemExit('inconsistent boot and root slots')
for key, value in dict(IMAGE_CONTRACT=path, ROOT_KIND=kind,
                       BOOT_FILE=b['partition']+'-unsigned.img', ROOT_FILE=root+ext,
                       ROOT_PART_BYTES=size, BOOT_LIMIT=b['partition_bytes']-b['certificate_reserve']).items():
    print(f'export SC_{key}={shlex.quote(str(value))}')
PY
)
  eval "$settings"
  SC_BOOT_DTIMG=$(python3 -I -c 'import json,sys; a=[x for x in json.load(open(sys.argv[1]))["device-tree"]["artifacts"] if x.endswith(".dtimg")]; assert len(a)==1, a; print(a[0])' "$P/$DEV_KERNEL_COHORT_MANIFEST")
elif [ "$DEV_QUALIFICATION_TARGET" != release ]; then
  # The profile names a firmware qualification target: a refused gate is an error, not a
  # rootfs-only build.
  cat "$A/firmware-assembly-verify.txt"; echo "ERROR: firmware assembly refused for $DEV_QUALIFICATION_TARGET"; exit 1
else
  SC_FIRMWARE_ASSEMBLY=0
  SC_BOOT_DTIMG=
fi
echo "firmware assembly: $SC_FIRMWARE_ASSEMBLY, target $DEV_QUALIFICATION_TARGET ($(tail -1 "$A/firmware-assembly-verify.txt"))" | tee "$A/firmware-assembly.txt"
export SC_FIRMWARE_ASSEMBLY SC_BOOT_DTIMG

# Hardware capabilities from SC-KERNEL records only (fitted / kernel / board-bound / qualified).
python3 -I "$D/tools/hardware-capabilities.py" --product "$P" --device-profile "$SC_DEVICE_PROFILE" > "$A/hardware-capabilities.json" \
  || { cat "$A/hardware-capabilities.json"; exit 1; }
compose_distribution

export SC_KERNEL_COHORT="$COHORT" SC_PRIVATE_DIR=/work/private FAKEROOTDONTTRYCHOWN=1
# Development builds may reuse OpenWrt's own built host tools and toolchain from an earlier
# build of the same tree and toolchain configuration (optional input /work/toolchain-stage);
# OpenWrt's stamps then skip those stages. Release qualification builds run without it.
bash "$D/tools/toolchain-identity.sh" "$T" > "$A/toolchain-identity.txt"
STAGE_DIRS='^(staging_dir/(host|hostpkg|toolchain-[^/]+)|build_dir/(host|hostpkg|toolchain-[^/]+))(/|$)|^\.toolchain-stage-identity$'
if [ -f /work/toolchain-stage/toolchain-stage.tar.zst ]; then
  S=/work/toolchain-stage/toolchain-stage.tar.zst
  # Fail closed: identity must match exactly, and members must stay inside the stage dirs.
  tar --zstd -xOf "$S" .toolchain-stage-identity > /work/stage-identity.txt \
    || { echo "ERROR: toolchain stage carries no identity"; exit 1; }
  cmp /work/stage-identity.txt "$A/toolchain-identity.txt" || {
    echo "ERROR: toolchain stage identity differs from this build; refusing reuse"
    diff /work/stage-identity.txt "$A/toolchain-identity.txt" || true; exit 1; }
  if tar --zstd -tf "$S" | sed 's#^\./##' | grep -vE "$STAGE_DIRS" | grep -q .; then
    echo "ERROR: toolchain stage has members outside its directories"; exit 1
  fi
  tar -C "$T" --zstd --no-same-owner -xf "$S" --exclude=.toolchain-stage-identity
  echo "toolchain stage reused: $(sha256sum "$S" | cut -c1-16) (identity verified)"
  echo reused > "$A/toolchain-stage.txt"
else
  echo clean > "$A/toolchain-stage.txt"
fi
echo "===== tools and toolchain ====="
make -j"$SCBUILD_JOBS" tools/install toolchain/install > "$A/toolchain.log" 2>&1 || {
  make -j1 V=s tools/install toolchain/install >> "$A/toolchain.log" 2>&1 || { tail -100 "$A/toolchain.log"; gzip -9n "$A/toolchain.log"; exit 1; }; }
gzip -9n "$A/toolchain.log"
# Export the stage for later development builds (same tree, same toolchain config), only
# when this build produced it; a reused stage is already in the CAS.
if [ "$(cat "$A/toolchain-stage.txt")" = clean ]; then
  cp "$A/toolchain-identity.txt" "$T/.toolchain-stage-identity"
  tar --sort=name --mtime="@$SOURCE_DATE_EPOCH" --owner=0 --group=0 --numeric-owner -C "$T" \
    -cf - .toolchain-stage-identity $(cd "$T" && ls -d staging_dir/host staging_dir/hostpkg staging_dir/toolchain-* build_dir/host build_dir/hostpkg build_dir/toolchain-* 2>/dev/null) \
    | zstd -q -T0 -10 > "$A/toolchain-stage.tar.zst"
  rm -f "$T/.toolchain-stage-identity"
fi
echo "===== build ====="
make -j"$SCBUILD_JOBS" > "$A/build.log" 2>&1 || {
  echo "parallel build failed; retrying serially for a readable log"
  make -j1 V=s >> "$A/build.log" 2>&1 || { tail -150 "$A/build.log"; gzip -9n "$A/build.log"; exit 1; }; }
gzip -9n "$A/build.log"

B=$(dirname "$(find bin/targets -name '*.manifest' | head -1)")
# OpenWrt ignores device image failures. Never mix board outputs.
shopt -s nullglob
roots=("$B"/*-"$DEV_OPENWRT_DEVICE"-*rootfs.squashfs)
shopt -u nullglob
[ "${#roots[@]}" = 1 ] || { echo "ERROR: expected one root image for $DEV_OPENWRT_DEVICE"; exit 1; }
ROOT=${roots[0]}
for f in "$B"/*.manifest "$ROOT" "$B"/profiles.json "$B"/sha256sums "$B"/*.buildinfo "$B"/openwrt-imagebuilder-*; do
  [ -f "$f" ] && cp "$f" "$A/"
done
tar --sort=name --mtime="@$SOURCE_DATE_EPOCH" --owner=0 --group=0 --numeric-owner -C bin -cf - packages "${B#bin/}/packages" \
  | zstd -q -19 -T0 > "$A/packages.tar.zst"

echo "===== root filesystem checks ====="
UNSQ=staging_dir/host/bin/unsquashfs4
"$UNSQ" -lln "$ROOT" > "$A/rootfs-listing.txt"
awk '$1 ~ /^[-dlcbps][-r][-w]/ && $2 != "0/0" {print}' "$A/rootfs-listing.txt" > "$A/rootfs-nonroot-owners.txt"
[ ! -s "$A/rootfs-nonroot-owners.txt" ] || { echo "ERROR: non-root owners in rootfs"; head "$A/rootfs-nonroot-owners.txt"; exit 1; }
# Unpack the file trees only: the image legitimately carries device nodes (base-files'
# /dev/console) that an unprivileged extraction cannot create. Ownership was checked on the
# complete listing above.
rm -rf /work/rootfs && "$UNSQ" -q -n -no-xattrs -d /work/rootfs "$ROOT" etc lib usr bin sbin www > /dev/null
grep -E '^c' "$A/rootfs-listing.txt" > "$A/rootfs-device-nodes.txt" || true
# Capability closure: every selected device capability has its kernel modules (image or
# built in) and runtime packages; module dependencies, PCI hosts and script module loads
# resolve (check-capability-closure.py; E5 candidate 3, 29 Nov).
python3 -I "$D/tools/check-capability-closure.py" --rootfs /work/rootfs --cohort "$COHORT" --product "$P" \
  --device-profile "$SC_DEVICE_PROFILE" --output "$A/capability-closure.json" \
  || { echo "ERROR: capability closure refused"; exit 1; }
# Packaged upstream payloads are installed exactly as their provenance records (the theme's
# CSS was rewritten by the build's minifier on E5 candidate 3, 29 Nov).
for prov in /work/rootfs/usr/share/doc/*/PROVENANCE.json; do
  [ -e "$prov" ] || continue
  python3 -I - "$prov" /work/rootfs <<'PY' || { echo "ERROR: installed files differ from $prov"; exit 1; }
import hashlib, json, sys
from pathlib import Path
prov, root = json.loads(Path(sys.argv[1]).read_text()), Path(sys.argv[2])
bad = []
for rel, want in prov["files"].items():
    want = want if isinstance(want, str) else want["sha256"]
    top, _, rest = rel.partition("/")
    f = root / ("www/" + rest if top == "htdocs" else rest)
    got = hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else "absent"
    if got != want:
        bad.append(f"{rel}: {got[:12]} (expected {want[:12]})")
print(f"{prov['package']}: {len(prov['files'])} files, {len(bad)} differ")
for b in bad:
    print("  " + b)
sys.exit(1 if bad else 0)
PY
done
if [ "$SC_FIRMWARE_ASSEMBLY" = 1 ]; then
  prefix=${ROOT%rootfs.squashfs}
  BOOT_IMG="$prefix$SC_BOOT_FILE"
  ROOT_IMG="$prefix$SC_ROOT_FILE"
  cp "$BOOT_IMG" "$ROOT_IMG" "$A/"
  root_arg=--ubi
  if [ "$SC_ROOT_KIND" = emmc-gpt ]; then root_arg=--emmc; fi
  python3 -I "$D/tools/check-firmware-image.py" --contract "$SC_IMAGE_CONTRACT" \
    --cohort "$COHORT" --cohort-manifest "$P/$DEV_KERNEL_COHORT_MANIFEST" --boot "$BOOT_IMG" \
    "$root_arg" "$ROOT_IMG" --squashfs "$ROOT" --rootfs-tree /work/rootfs --product "$P" \
    --output "$A/firmware-image-admission.json"
  (cd "$A" && sha256sum "$(basename "$BOOT_IMG")" "$(basename "$ROOT_IMG")" "$(basename "$ROOT")") > "$A/SHA256SUMS.unsigned"
  # Runtime-image admission (ADR-0020): native conformance report from fixtures executed
  # against the installed files, then SC-KERNEL's verifier from this source snapshot.
  if [ -n "$DEV_KERNEL_LOCK" ]; then
    python3 -I "$D/tools/runtime-image-report.py" --manifest "$P/$DEV_KERNEL_COHORT_MANIFEST" \
      --lock "$P/$DEV_KERNEL_LOCK" --cohort "$COHORT" --rootfs-tree /work/rootfs --rootfs-artifact "$ROOT" \
      --firmware-admission "$A/firmware-image-admission.json" --product "$P" \
      --source-commit "$(cat "$P/SOURCE_COMMIT")" --job "$SCBUILD_JOB_ID" \
      --evidence "$A/runtime-image-evidence" --output "$A/runtime-image-report.json"
    python3 -I "$P/platform/kernel/common/tools/verify-runtime-image.py" "$P/$DEV_KERNEL_COHORT_MANIFEST" \
      --kernel-artifacts "$COHORT" --rootfs /work/rootfs --rootfs-artifact "$ROOT" \
      --report "$A/runtime-image-report.json" > "$A/runtime-image-admission.json"
    cat "$A/runtime-image-admission.json"
    python3 -I - "$A/assembly-provenance.json" "$P" "$DEV_KERNEL_LOCK" "${KV#$P/}" <<'PY'
import hashlib, json, sys
from pathlib import Path
out, p, lock, kv = sys.argv[1:]
l = json.loads((Path(p) / lock).read_text())
json.dump({'schema': 1, 'kernel-lock': lock, 'kernel-lock-sha256': hashlib.sha256((Path(p) / lock).read_bytes()).hexdigest(),
           'kernel-input-verifier': {'source-commit': l['verifier-source-commit'], 'path': kv},
           'runtime-image-verifier': {'source-commit': (Path(p) / 'SOURCE_COMMIT').read_text().strip(),
                                      'path': 'platform/kernel/common/tools/verify-runtime-image.py'}},
          open(out, 'w'), indent=1)
PY
  fi
fi
python3 -I "$D/tools/image-manifest.py" --rootfs /work/rootfs --bin bin --cohort "$COHORT" \
  --admission "$A/kernel-cohort-admission.json" --product "$P" --device-profile "$SC_DEVICE_PROFILE" \
  --artifacts "$A/$(basename "$ROOT")" --hardware "$A/hardware-capabilities.json" --output "$A/image-manifest.json" \
  $( [ "$SC_FIRMWARE_ASSEMBLY" != 1 ] || echo --firmware-admission "$A/firmware-image-admission.json" )
if [ "$SC_FIRMWARE_ASSEMBLY" = 1 ]; then
  CONTAINER="Unsigned board container ($SC_BOOT_FILE, $SC_ROOT_FILE) admitted offline for $DEV_QUALIFICATION_TARGET; board signing is a separate private step"
elif [ "${SC_DEVELOPMENT_ROOTFS:-0}" = 1 ]; then
  CONTAINER='Private development root only. No firmware release admission.'
else
  CONTAINER='No board container (cohort scope does not permit firmware assembly)'
fi
printf '%s\n' "Distribution $DEV_TARGET/$DEV_OPENWRT_DEVICE built: root filesystem, packages, ImageBuilder, manifest" \
  "Every kernel module in the image is byte-identical to the admitted cohort; all files root-owned" \
  "$CONTAINER" 'No hardware qualification. This build confers no deployment authority.' > "$A/BUILD-STATUS.txt"
echo "===== DISTRIBUTION COMPLETE ====="
