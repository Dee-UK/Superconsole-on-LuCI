#!/bin/bash
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/display/tm1646
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$P/tests/check_protocol.py" > "$A/protocol-lifecycle-boundaries.txt"
python3 -I - "$A/schema-tool-availability.json" <<'PYTOOLS'
import importlib.util,json,sys
from pathlib import Path
Path(sys.argv[1]).write_text(json.dumps({'version':1,'tools':{n:bool(importlib.util.find_spec(n)) for n in ('yaml','jsonschema','dtschema')},'full-dt-schema-qualification':'Not inferred from C/protocol tests'},indent=2)+'\n')
PYTOOLS
printf '%s\n' 'Owned encoder, full-RAM/chunked bus protocol, GPIO-error recovery and actual driver callback lifetime models pass under native ASan/UBSan. No hardware access.' > "$A/BUILD-STATUS.txt"
