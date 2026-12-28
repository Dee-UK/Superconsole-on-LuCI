#!/bin/bash
set -euo pipefail
umask 022
R=/work/recipe/src/platform/kernel/mt6890
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
# The complete persistent94 BSP is a pinned reference seed. Only the reviewed
# shared memory delta changes here; K2-K7 reconciliation remains separate.
python3 - "$R" "$A" <<'PY'
import importlib.util
import json
from pathlib import Path
import sys
base = Path(sys.argv[1])
spec = importlib.util.spec_from_file_location('memory_closure', base/'recipe/complete-memory.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
lock_path = base/'memory-closure.lock.json'
lock = json.loads(lock_path.read_text())
kernel = Path('/work/source/linux')
for name, expected in lock['imports'].items():
    if m.digest((kernel/name).read_bytes()) != expected:
        raise ValueError('reference memory input differs: '+name)
rows = json.loads((base/'source.lock.json').read_text())['memory']['files']
# This accepted BSP already wires its memory Kconfig/Makefile. Do not replace
# board/BSP parent files with the standalone generic compiler-gate hooks.
lock['parents'] = {}
changes = m.complete(kernel, Path('/work/donor'), lock, rows)
receipt = {'stage':'persistent94-memory-delta',
           'baseline_cas_sha256':'344f0ae78d044307050a6fb4a2964086fbab4670df9f076b35ce447b9d027afb',
           'lock_sha256':m.digest(lock_path.read_bytes()), 'changes':changes,
           'unreconciled':'K2-K7 remain the pinned reference BSP'}
(Path(sys.argv[2])/'memory-reference-delta.json').write_text(json.dumps(receipt,indent=2)+'\n')
PY
bash /work/compiler/e5-kernel.sh
printf '%s\n' 'Source delta: shared K1 memory diagnostics and declarations' \
    'Remaining BSP: persistent94 reference, K2-K7 unreconciled' >> "$A/BUILD-STATUS.txt"
