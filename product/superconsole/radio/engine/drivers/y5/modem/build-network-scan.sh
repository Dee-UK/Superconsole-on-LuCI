#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
# Dynamic musl is required for dlopen of the modem's own SDK library.
zig cc -target aarch64-linux-musl -dynamic -O2 -s -std=c11 -D_DEFAULT_SOURCE -o ../network-scan.aarch64 network-scan.c -ldl

zig cc -target aarch64-linux-musl -dynamic -O2 -s -std=c11 -D_DEFAULT_SOURCE -o ../network-scan-native.aarch64 network-scan-native.c -ldl
