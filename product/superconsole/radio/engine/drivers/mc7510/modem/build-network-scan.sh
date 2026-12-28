#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
CC="${CROSS_CC:-aarch64-linux-musl-gcc}"
"$CC" -O2 -Wall -Wextra -fPIC -shared interpose.c lifecycle.c cellscan_raw.c -ldl -lpthread -o ../network-scan.so
"$CC" -O2 -Wall -Wextra bound.c -o ../network-scan-bound.aarch64
