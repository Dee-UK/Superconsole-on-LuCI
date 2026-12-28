#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$R/common/tests/test_module_exports.py" > /work/module-export-tests.raw.txt 2>&1
python3 -I "$R/legacy-mc7510/tests/test_nft_reference.py" > /work/nft-reference-tests.raw.txt 2>&1
for kind in module-export nft-reference; do
    python3 -I "$R/common/tools/canonicalize-test-receipt.py" \
        --input "/work/$kind-tests.raw.txt" --output "$A/$kind-tests.txt" --policy "$A/$kind-test-policy.json"
done
python3 -I "$R/legacy-mc7510/tools/inspect-nft-reference.py" \
    --image /work/image/Image.private.bin --core /work/core/nf_tables.private.ko \
    --provider /work/provider/nfnetlink.private.ko --out "$A/legacy-nft-reference.json"
python3 -I - "$A/legacy-nft-reference.json" <<'PY'
import json,sys
r=json.load(open(sys.argv[1]))
assert r['complete-symbol-reference-closure'] is True
assert r['core-strong-imports']==124 and r['provider-strong-imports']==27
assert sum(v['owner']=='stock-nfnetlink' for v in r['core-import-resolution'].values())==8
assert all(v['owner']=='retained-kernel' for v in r['provider-import-resolution'].values())
assert r['symbol-crc-validations']==0 and r['new-module-admission'] is False
PY
printf '%s\n' 'Exact historical adapted nft core and stock nfnetlink dependency reference against retained signed 5.4.238 Image. Positive export/name evidence only; historical dormant transactions do not qualify packet ABI, NAT, complete fw4, replacement kernel or deployment. No module code executed or device contacted.' > "$A/BUILD-STATUS.txt"
