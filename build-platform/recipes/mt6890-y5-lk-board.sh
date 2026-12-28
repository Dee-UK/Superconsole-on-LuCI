#!/bin/bash
set -euo pipefail
C=/work/recipe/src/platform/kernel/common
M=/work/recipe/src/platform/kernel/mt6890
B=/work/baseline/cohort
N=/work/native
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$C/tools/verify-artifacts.py" "$M/cohorts/y5-power-1.json" "$B" > "$A/baseline-admission.json"
test "$(sha256sum "$N/dtc" | cut -d' ' -f1)" = 42fc034f79d926b9a054db43bff19c53a4aa70db5ae15ad447f3b080ab808511
SC_DTC="$N/dtc" python3 -I "$C/tests/test_board_dt.py" > /work/board.raw.txt 2>&1
python3 -I "$C/tests/test_lk_root_handoff.py" > /work/lk-root.raw.txt 2>&1
for name in board lk-root; do
    python3 -I "$C/tools/canonicalize-test-receipt.py" --input "/work/$name.raw.txt" \
        --output "$A/$name-tests.txt" --policy "$A/$name-test-policy.json"
done
python3 -I "$C/tools/check-lk-root-source.py" --source /work/lk --lock "$M/y5-lk-handoff-source.lock.json" \
    --contract "$M/dts/y5-lk-root.contract.json" --model "$C/tests/lk-root-model.c" \
    --no-sanitize --out "$A/native-lk-slot-hook.json" > "$A/native-lk-slot-hook.txt" 2>&1
python3 -I "$C/tools/prepare-board-dt.py" --board "$B/kernel-native-board.dtb" \
    --contract "$M/dts/y5-lk-root-board.contract.json" --dtc "$N/dtc" --output /work/lk-board
cp /work/lk-board/kernel-native-board.dtb "$A/kernel-lk-root-board.dtb"
cp /work/lk-board/native-board-dt.json "$A/lk-root-board-dt.json"
python3 -I "$C/tools/check-lk-root-handoff.py" --dtb "$A/kernel-lk-root-board.dtb" \
    --config "$B/kernel.config" --inventory "$M/dts/y5-storage-reference.json" \
    --contract "$M/dts/y5-lk-root.contract.json" \
    --lk-board-header /work/lk/target/evb6890v1_64_cpe_emmc/include/boot_part.h --out "$A/lk-root-handoff.json"
python3 -I - "$C" "$M" "$B" <<'PY'
from pathlib import Path
import json,runpy,sys
c,m,b=map(Path,sys.argv[1:]);api=runpy.run_path(str(c/'tools/check-lk-root-handoff.py'))
contract=json.loads((m/'dts/y5-lk-root.contract.json').read_text())
config={line.split('=',1)[0]:line.split('=',1)[1] for line in (b/'kernel.config').read_text().splitlines() if line.startswith('CONFIG_') and '=' in line}
try:api['inspect'](api['properties']((b/'kernel-native-board.dtb').read_bytes()),config,json.loads((m/'dts/y5-storage-reference.json').read_text()),contract)
except ValueError as exc:
 if str(exc)!='one terminated native command line required':raise
else:raise ValueError('earlier board missing native LK seed was admitted')
PY
python3 -I "$C/tools/dt-table.py" --dtb "$A/kernel-lk-root-board.dtb" \
    --output "$A/kernel-lk-root-board.dtimg" --receipt "$A/lk-root-dt-table.json"
python3 -I "$C/tools/check-power-domains.py" --dtb "$A/kernel-lk-root-board.dtb" --binding "$N/mt6890-power.h" \
    --contract "$M/dts/y5-power-domains.contract.json" --output "$A/power-domain-links.json"
printf '%s\n' 'Source-derived Y5 LK root-seed board input only; native slot-hook and input regressions. Kernel/config/modules unchanged. DT power links do not prove bound consumers. Matching live LK, root signature, firmware and recovery admission remain open; no deployment.' > "$A/BUILD-STATUS.txt"
