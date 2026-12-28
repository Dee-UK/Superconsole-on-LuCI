#!/bin/bash
# Board container assembly from an admitted distribution root (SC-INTEGRATION; offline, no
# device access, no compilation). Rebuilds only the UBI container with the board recipe's own
# definition (targets/common/ubi-static-rootfs.sh, shared with the OpenWrt image Makefile),
# using the host tools of the release build that produced the root, then repeats every
# admission the distribution recipe applies to the board container:
#   kernel lock (frozen verifier), cohort firmware-assembly scope, assembled-image admission
#   (now with static-volume alignment and block-visible SquashFS readability), runtime-image
#   admission (ADR-0020) on the installed files of that root.
# Inputs: the release's root SquashFS and unsigned boot image, both by CAS hash; the release's
# tools stage; the kernel cohort; the product source. Their hashes go into the provenance.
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
COHORT=/work/kernel/cohort
ROOT=/work/root/rootfs.squashfs
STAGE=/work/stage/toolchain-stage.tar.zst
: "${SC_DEVICE_PROFILE:?}" "${SOURCE_DATE_EPOCH:?}" "${SC_RELEASE_JOB:?}"
export HOME=/tmp LC_ALL=C TZ=UTC SOURCE_DATE_EPOCH
test "$(id -u)" != 0 || { echo "ERROR: must not run as root"; exit 1; }
eval "$(python3 -I - "$P/$SC_DEVICE_PROFILE" <<'PY'
import shlex, sys, tomllib
d = tomllib.load(open(sys.argv[1], 'rb'))
for k in ('kernel_cohort', 'kernel_cohort_manifest', 'kernel_lock'):
    print(f'DEV_{k.upper()}={shlex.quote(d[k])}')
print('DEV_QUALIFICATION_TARGET=' + shlex.quote(d.get('qualification_target', 'release')))
PY
)"
BOARD=$(basename "$(dirname "$SC_DEVICE_PROFILE")")
CONTRACT="$P/devices/$BOARD/image.toml"

KV=$(python3 -I "$D/tools/check-kernel-lock.py" "$P" "$DEV_KERNEL_LOCK" "$DEV_KERNEL_COHORT" \
  "$DEV_KERNEL_COHORT_MANIFEST" "$DEV_QUALIFICATION_TARGET" "$COHORT")
echo "kernel lock $DEV_KERNEL_LOCK satisfied; kernel-input verifier from ${KV#$P/}"
python3 -I "$KV/verify-artifacts.py" "$P/$DEV_KERNEL_COHORT_MANIFEST" "$COHORT" \
  --firmware-assembly --qualification-target "$DEV_QUALIFICATION_TARGET" > "$A/firmware-assembly-verify.txt" 2>&1 \
  || { cat "$A/firmware-assembly-verify.txt"; echo "ERROR: firmware assembly refused"; exit 1; }
echo "firmware assembly: target $DEV_QUALIFICATION_TARGET ($(tail -1 "$A/firmware-assembly-verify.txt"))" | tee "$A/firmware-assembly.txt"

echo "===== release host tools ====="
H=/work/host && mkdir -p "$H"
tar -C "$H" --zstd --no-same-owner -xf "$STAGE" staging_dir/host
UBINIZE="$H/staging_dir/host/bin/ubinize" UNSQ="$H/staging_dir/host/bin/unsquashfs4"
"$UBINIZE" --version | head -1
"$UNSQ" -version 2>&1 | head -1 || true

echo "===== board container ====="
geometry=$(python3 -I - "$CONTRACT" <<'PY'
import sys, tomllib
c = tomllib.load(open(sys.argv[1], 'rb'))
r, boot = c['root'], c['boot']['partition']
if boot not in ('boot_a','boot_b') or r['mtd_name'] != 'rootfs_' + boot[-1]:
    raise SystemExit('mismatched NAND slots')
print(f"BOOT=/work/boot/{boot}-unsigned.img ROOT_FILE={r['mtd_name']}.ubi")
print(f"PEB={r['erase_block']} PAGE={r['page']} ALIGN={r['static_alignment']} MAX={r['max_root_bytes']} "
      f"PART={r['size']} RESERVE={r['ubi_bad_peb_reserve']} INTERNAL={r['ubi_internal_pebs']}")
PY
)
eval "$geometry"
UBI_IMG="$A/$ROOT_FILE"
sh "$D/targets/common/ubi-static-rootfs.sh" "$UBINIZE" "$ROOT" "$UBI_IMG" "$PEB" "$PAGE" "$ALIGN" "$MAX" "$SOURCE_DATE_EPOCH" "$PART" "$RESERVE" "$INTERNAL" \
  | tee "$A/ubi-static-rootfs.txt"
rm -rf /work/rootfs && "$UNSQ" -q -n -no-xattrs -d /work/rootfs "$ROOT" etc lib usr bin sbin www > /dev/null
python3 -I "$D/tools/check-firmware-image.py" --contract "$CONTRACT" --cohort "$COHORT" \
  --cohort-manifest "$P/$DEV_KERNEL_COHORT_MANIFEST" --boot "$BOOT" --ubi "$UBI_IMG" --squashfs "$ROOT" \
  --rootfs-tree /work/rootfs --product "$P" --unsquashfs "$UNSQ" --output "$A/firmware-image-admission.json"
python3 -I "$D/tools/runtime-image-report.py" --manifest "$P/$DEV_KERNEL_COHORT_MANIFEST" \
  --lock "$P/$DEV_KERNEL_LOCK" --cohort "$COHORT" --rootfs-tree /work/rootfs --rootfs-artifact "$ROOT" \
  --firmware-admission "$A/firmware-image-admission.json" --product "$P" \
  --source-commit "$(cat "$P/SOURCE_COMMIT")" --job "$SCBUILD_JOB_ID" \
  --evidence "$A/runtime-image-evidence" --output "$A/runtime-image-report.json"
python3 -I "$P/platform/kernel/common/tools/verify-runtime-image.py" "$P/$DEV_KERNEL_COHORT_MANIFEST" \
  --kernel-artifacts "$COHORT" --rootfs /work/rootfs --rootfs-artifact "$ROOT" \
  --report "$A/runtime-image-report.json" > "$A/runtime-image-admission.json"
cat "$A/runtime-image-admission.json"
(cd "$A" && sha256sum "$ROOT_FILE") > "$A/SHA256SUMS.unsigned"
sha256sum "$BOOT" "$ROOT" | sed 's#/work/[a-z]*/##' >> "$A/SHA256SUMS.unsigned"
python3 -I - "$A/assembly-provenance.json" "$P" "$DEV_KERNEL_LOCK" "${KV#$P/}" "$SC_RELEASE_JOB" "$ROOT" "$BOOT" "$STAGE" <<'PY'
import hashlib, json, sys
from pathlib import Path
out, p, lock, kv, release, root, boot, stage = sys.argv[1:]
h = lambda f: hashlib.sha256(Path(f).read_bytes()).hexdigest()
l = json.loads((Path(p) / lock).read_text())
json.dump({'schema': 1, 'kind': 'board-container-assembly',
           'release-job': release, 'rootfs-squashfs-sha256': h(root), 'boot-unsigned-sha256': h(boot),
           'host-tools-stage-sha256': h(stage),
           'kernel-lock': lock, 'kernel-lock-sha256': h(Path(p) / lock),
           'kernel-input-verifier': {'source-commit': l['verifier-source-commit'], 'path': kv},
           'runtime-image-verifier': {'source-commit': (Path(p) / 'SOURCE_COMMIT').read_text().strip(),
                                      'path': 'platform/kernel/common/tools/verify-runtime-image.py'},
           'note': 'root filesystem and boot image are the release build bytes; only the UBI container is assembled here'},
          open(out, 'w'), indent=1)
PY
# Optional continuation of a completed native distribution compilation. The
# matching package archive lets the existing manifest checker verify every
# installed APK/module without recompiling or modifying the compiled root.
if [ "${SC_ASSEMBLY_PACKAGES:-0}" = 1 ]; then
  mkdir /work/compiled-bin
  tar --zstd -xf /work/packages/packages.tar.zst -C /work/compiled-bin
  FEATURES=$(python3 -I -c 'import sys,tomllib;print(",".join(tomllib.load(open(sys.argv[1],"rb"))["kernel_features"]))' "$P/$SC_DEVICE_PROFILE")
  python3 -I "$D/tools/check-kernel-cohort.py" "$COHORT" --features "$FEATURES" > "$A/kernel-cohort-admission.json"
  python3 -I "$D/tools/hardware-capabilities.py" --product "$P" --device-profile "$SC_DEVICE_PROFILE" > "$A/hardware-capabilities.json"
  python3 -I "$D/tools/check-capability-closure.py" --rootfs /work/rootfs --cohort "$COHORT" --product "$P" \
    --device-profile "$SC_DEVICE_PROFILE" --output "$A/capability-closure.json"
  python3 -I "$D/tools/image-manifest.py" --rootfs /work/rootfs --bin /work/compiled-bin --cohort "$COHORT" \
    --admission "$A/kernel-cohort-admission.json" --product "$P" --device-profile "$SC_DEVICE_PROFILE" \
    --artifacts "$ROOT" "$BOOT" "$UBI_IMG" --hardware "$A/hardware-capabilities.json" \
    --firmware-admission "$A/firmware-image-admission.json" --output "$A/image-manifest.json"
fi
printf '%s\n' "Board container $ROOT_FILE assembled from release $SC_RELEASE_JOB (root $(sha256sum "$ROOT" | cut -c1-16), boot $(sha256sum "$BOOT" | cut -c1-16))" \
  "Assembled-image and runtime-image admission passed; unsigned; no hardware qualification; deployment not authorised" > "$A/BUILD-STATUS.txt"
cat "$A/BUILD-STATUS.txt"
