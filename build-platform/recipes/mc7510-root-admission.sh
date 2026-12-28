#!/bin/sh
set -eu
# The transform pins the superblock timestamp explicitly and preserves inode
# timestamps. squashfs-tools rejects combining that option with this variable.
unset SOURCE_DATE_EPOCH
SDK=$(find /work/sdk -name rules.mk -print | sed 's|/rules.mk$||' | head -1)
test -x "$SDK/staging_dir/host/bin/fakeroot"
export STAGING_DIR_HOST="$SDK/staging_dir/host"
export FAKEROOTDONTTRYCHOWN=1
mkdir -p "$SCBUILD_ARTIFACTS"
"$SDK/staging_dir/host/bin/fakeroot" -- python3 -I /work/control/reconcile-root-metadata.py \
    --base /work/base/rootfs-b.img --control /work/control/metadata.json \
    --authority /work/control/authority.json --tools /work/tools \
    --work /work/root-build --output "$SCBUILD_ARTIFACTS"
