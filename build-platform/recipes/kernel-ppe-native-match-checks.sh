#!/bin/bash
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/ppe
A="$SCBUILD_ARTIFACTS"
case "$SC_KERNEL_SOC" in mt6890|mt6990) ;; *) exit 1 ;; esac
mkdir -p "$A"
python3 -I "$P/tests/check_native_match.py" --soc "$SC_KERNEL_SOC" \
    --reference "/work/reference/$SC_KERNEL_SOC" --out "$A/native-match-result.json" \
    > "$A/native-match-checks.txt" 2>&1
cc --version > "$A/compiler.txt"
printf '%s\n' 'Actual native match/dissector and direct/NEIGH IPv4 route/NAT/redirect construction into the unchanged frozen PPE parser; ASan/UBSan and producer mutation controls.' \
    'Native NUD declarations; explicit netdev/neighbour lookup, lock and reference boundaries. No ARP/packet execution, kernel payload change, runtime binding or hardware operation.' > "$A/BUILD-STATUS.txt"
