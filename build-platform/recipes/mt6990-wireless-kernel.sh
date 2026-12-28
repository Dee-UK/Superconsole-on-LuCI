#!/bin/bash
set -euo pipefail
S=/work/recipe/src/platform/kernel
L=/work/source/linux
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
# Admit the complete independently prepared source, not a historical build tree.
python3 -I - "$S" "$L" "$A" <<'PY'
import json,runpy,sys
from pathlib import Path
s,l,a=map(Path,sys.argv[1:])
compose=runpy.run_path(str(s/'common/source/compose.py'))
actual=compose['identity'](compose['inventory'](l))
lock=json.loads((s/'mt6990/bsp-overlay.lock.json').read_text())
if actual!=lock['composed_inventory_sha256']:raise ValueError('prepared source inventory differs')
(a/'source-input-check.json').write_text(json.dumps({'version':1,'complete-source-inventory':actual,'source-entries':91744,'scope':'Independent MT6990 wireless compiler candidate; accepted cohorts unchanged'},indent=2)+'\n')
PY
export SC_KERNEL_BASE_CONFIG=/work/config/kernel.config SC_KERNEL_WIRELESS_FAMILY=mt7996
if ! bash /work/recipe/src/build-platform/recipes/mt6990-common-kernel.sh > "$A/native-compile.log" 2>&1; then
    tail -60 "$A/native-compile.log"
    exit 1
fi
python3 -I - "$A" <<'PY'
import json,sys
from pathlib import Path
a=Path(sys.argv[1]);log=(a/'native-compile.log').read_text()
if 'warning:' in log or 'error:' in log:raise ValueError('compiler diagnostics require review against zero-warning baseline')
m=json.loads((a/'module-cohort.json').read_text())
required={'cfg80211','mac80211','mt76','mt76_connac_lib','mt7996e'}
if not required<={r['name'] for r in m['modules']}:raise ValueError('incomplete in-tree wireless module closure')
(a/'wireless-compiler-check.json').write_text(json.dumps({'version':1,'compiler-warning-count':0,'required-wireless-modules':sorted(required),'module-count':m['module_count'],'matching-crc-imports':m['versioned_imports_matching'],'firmware-inventory-complete':False,'fitted-radio-qualified':False,'hardware-qualified':False,'firmware-ready':False},indent=2)+'\n')
PY
