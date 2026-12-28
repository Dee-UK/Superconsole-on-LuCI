#!/usr/bin/env bash
# Cross-compiles the on-modem MIPC neighbour helper for the Y5 (aarch64 musl).
set -euo pipefail
cd "$(dirname "$0")"
zig cc -target aarch64-linux-musl -shared -Wl,-soname,libmipc_msg.so -o stub/libmipc_msg.so stub/mipc_stub.c
zig cc -target aarch64-linux-musl -O2 -s -o mipc-neighbours.aarch64 mipc-neighbours.c -Lstub -lmipc_msg
echo "built $(pwd)/mipc-neighbours.aarch64"
