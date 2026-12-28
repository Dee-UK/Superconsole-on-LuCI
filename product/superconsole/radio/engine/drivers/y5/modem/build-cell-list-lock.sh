#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
# Dynamic musl is required for dlopen of the modem's own SDK library.
zig cc -target aarch64-linux-musl -dynamic -O2 -s -std=c11 -D_DEFAULT_SOURCE -o ../cell-list-lock.aarch64 cell-list-lock.c -ldl
echo "built $(cd .. && pwd)/cell-list-lock.aarch64"
