#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
"${ZIG:-zig}" cc -target aarch64-linux-musl -static -Os -Wall -Wextra ../../../mipc/helpers/cell-lock-native.c -o ../cell-lock-native.aarch64
