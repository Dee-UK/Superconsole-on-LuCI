#!/bin/bash
set -euo pipefail
I=/work/compiled
C=/work/recipe/src/platform/kernel/common
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I - "$I" /work/recipe/src/platform/kernel/mt6990/kernel3.lock.json <<'PY'
import hashlib,json,sys
from pathlib import Path
root=Path(sys.argv[1]);lock=json.loads(Path(sys.argv[2]).read_text());origin=json.loads((root/'origin.json').read_text())
for field in ['source-commit','archive-manifest-sha256','kernel-config-sha256','symvers-sha256','kernel-image-sha256']:
    if origin[field]!=lock[field]:raise ValueError('retained origin differs: '+field)
if origin['build-id']!=lock['original-job'] or len(origin['modules'])!=lock['module-count']:raise ValueError('retained build identity differs')
if (root/'kernel.release').read_text().strip()!=lock['kernel-release']:raise ValueError('retained release differs')
receipt=json.loads((root/'collection-receipt.json').read_text())
if not receipt['vmlinux-matches-original-archive'] or receipt['archive']['artifacts']['vmlinux']!=lock['vmlinux-sha256']:raise ValueError('original vmlinux identity differs')
PY
cp "$I/kernel.config" "$I/kernel.release" "$I/Module.symvers" "$I/System.map" \
    "$I/modules.order" "$I/modules.builtin" "$I/modules.builtin.modinfo" "$I/Image.abi-only" "$I/collection-receipt.json" "$A/"
cp "$I/origin.json" "$A/module-origin.json"
python3 -I "$C/tools/verify-cohort.py" --symvers "$A/Module.symvers" --modules "$I/modules" \
    --kernel-release 6.18.44-er701-openwrt3 --config "$A/kernel.config" \
    --origin "$A/module-origin.json" --kernel-image "$A/Image.abi-only" --output "$A/module-cohort.json"
python3 -I - "$A" <<'PY'
from pathlib import Path
import gzip,json,sys
root=Path(sys.argv[1]);raw=(root/'Image.abi-only').read_bytes()
with (root/'Image.gz').open('wb') as out:
    with gzip.GzipFile(filename='',mode='wb',fileobj=out,mtime=0) as compressed:compressed.write(raw)
r=json.loads((root/'module-cohort.json').read_text());assert r['module_count']==110 and r['versioned_imports_matching']==0
(root/'module-count.txt').write_text(str(r['module_count'])+'\n')
PY
(cd "$I/modules"; find . -type f -name '*.ko' -print0 | sort -z |
    tar --null -T - --mtime=@0 --owner=0 --group=0 --numeric-owner -czf "$A/modules.tar.gz")
python3 -I "$C/tools/feature-manifest.py" --profile "$C/features/profiles/er701.json" \
    --config "$A/kernel.config" --cohort "$A/module-cohort.json" --output "$A/features.json"
printf '%s\n' 'Existing MT6990 kernel3 compiled outputs collected; no compilation or source modification' \
    '110 exact-build modules; MODVERSIONS disabled, no symbol CRC claim' \
    'Image.gz is deterministic compression of the original diagnostic Image.abi-only' \
    'No board DT, firmware completion, hardware qualification or deployment authorization' > "$A/BUILD-STATUS.txt"
