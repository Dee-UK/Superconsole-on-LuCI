#!/bin/bash
set -euo pipefail
C=/work/recipe/src/platform/kernel/common
M=/work/recipe/src/platform/kernel/mt6890
B=/work/baseline/cohort
N=/work/native
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$C/tools/verify-artifacts.py" "$M/cohorts/y5-memory-1.json" "$B" > "$A/baseline-admission.json"
python3 -I - "$N" <<'PY'
import hashlib,json,sys
from pathlib import Path
n=Path(sys.argv[1]); p=json.loads((n/'provenance.json').read_text())
expected={'dtc':'42fc034f79d926b9a054db43bff19c53a4aa70db5ae15ad447f3b080ab808511',
          'mt6890-power.h':'22f6bdaf687f7cae2712f6d7526abc44b8fb1e7fb1d99af7bc3a8a96eec60f84'}
if p['source-job']!='y5-210mu-memory-kernel-20261128t104601z-ba54':raise ValueError('native tool provenance differs')
for name,value in expected.items():
 if hashlib.sha256((n/name).read_bytes()).hexdigest()!=value or p['files'][name]['sha256']!=value:raise ValueError('native board tool differs')
PY
SC_DTC="$N/dtc" python3 -I "$C/tests/test_board_dt.py" > /work/board-v2.raw.txt 2>&1
python3 -I "$C/tests/test_power_domains.py" > /work/power-links.raw.txt 2>&1
for name in board-v2 power-links; do
    python3 -I "$C/tools/canonicalize-test-receipt.py" --input "/work/$name.raw.txt" \
        --output "$A/$name-tests.txt" --policy "$A/$name-test-policy.json"
done
python3 -I "$C/tools/prepare-board-dt.py" --board "$B/kernel-native-board.dtb" \
    --contract "$M/dts/y5-native-power-v2.contract.json" --dtc "$N/dtc" --output /work/power-board
cp /work/power-board/kernel-native-board.dtb "$A/kernel-native-board.dtb"
cp /work/power-board/native-board-dt.json "$A/power-board-dt.json"
python3 -I "$C/tools/check-power-domains.py" --dtb "$A/kernel-native-board.dtb" --binding "$N/mt6890-power.h" \
    --contract "$M/dts/y5-power-domains.contract.json" --output "$A/power-domain-links.json"
python3 -I - "$C" "$M" "$B" "$N" "$A" <<'PY'
import json,runpy,sys
from pathlib import Path
c,m,b,n,a=map(Path,sys.argv[1:]);api=runpy.run_path(str(c/'tools/check-power-domains.py'))
try:api['verify'](api['properties']((b/'kernel-native-board.dtb').read_bytes()),(n/'mt6890-power.h').read_bytes(),json.loads((m/'dts/y5-power-domains.contract.json').read_text()))
except ValueError as e:
 if 'power domain mismatch' not in str(e):raise
else:raise ValueError('original mismatched SGMII helper admitted')
tree=api['properties']((a/'kernel-native-board.dtb').read_bytes());del tree['/clkao/bring-up-pd-msdc']
try:api['verify'](tree,(n/'mt6890-power.h').read_bytes(),json.loads((m/'dts/y5-power-domains.contract.json').read_text()))
except ValueError:pass
else:raise ValueError('lost MSDC power hold admitted')
(a/'power-regression-controls.json').write_text(json.dumps({'version':1,'original-wrong-domain-refused':True,'lost-MSDC-hold-refused':True,'hardware-qualified':False},indent=2)+'\n')
PY
python3 -I "$C/tools/dt-table.py" --dtb "$A/kernel-native-board.dtb" --output "$A/kernel-native-board.dtimg" \
    --receipt "$A/power-dt-table.json"
cp "$N/provenance.json" "$A/native-tool-provenance.json"
printf '%s\n' 'Y5 external board-only correction: SGMII1 TOP=16; existing MSDC=10 lifetime hold explicitly preserved.' \
    'Accepted memory.1 kernel/config/modules are not recompiled or changed. No LK/root/signature/firmware/hardware admission.' > "$A/BUILD-STATUS.txt"
