#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
# Static executable: no runtime dependency on the vendor MIPC client library.
"${ZIG:-zig}" cc -target aarch64-linux-musl -static -Os -Wall ../../../mipc/helpers/network-scan-native.c -o ../network-scan-native.aarch64
