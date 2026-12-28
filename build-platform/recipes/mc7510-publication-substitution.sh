#!/bin/bash
set -euo pipefail
umask 022
export HOME=/tmp TZ=UTC LC_ALL=C
trap 'chmod -R u+w /work/base 2>/dev/null || :' EXIT
SDK=$(find /work/sdk -mindepth 1 -maxdepth 1 -type d -name 'openwrt-sdk-*')
python3 -I /work/update/compose-app.py "$SDK/staging_dir/host/bin/apk" "$SCBUILD_ARTIFACTS"
(cd "$SCBUILD_ARTIFACTS" && find publication -type f -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
