#!/bin/bash
set -euo pipefail
S=/work/source-tools/src/platform/kernel
L=/work/source/linux
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I - "$S" "$L" "$A" <<'PY'
import hashlib,json,runpy,sys
from pathlib import Path
s,l,a=map(Path,sys.argv[1:]);m=runpy.run_path(str(s/'common/source/compose.py'));lock=json.loads((s/'mt6990/bsp-overlay.lock.json').read_text());actual=m['identity'](m['inventory'](l))
if actual!=lock['composed_inventory_sha256']:raise ValueError('complete composed source differs before compilation')
proof=Path('/work/proof/source-composition.json').read_bytes()
if hashlib.sha256(proof).hexdigest()!='a105522349a8b72fd55efc6ad23c46abff335f9e1bc4b942780922ee96947286':raise ValueError('source preparation receipt differs')
if json.loads(proof)['composed_inventory_sha256']!=actual:raise ValueError('source and receipt identities differ')
(a/'source-composition.json').write_bytes(proof)
(a/'source-input-check.json').write_text(json.dumps({'version':1,'complete-source-inventory':actual,'source-entries':91744,'compiler-tools':'superconsole-kernel-tools-v18','comparison-target':'er701-6.18.44-sc-crc.1','scope':'Independent composed-source compiler repetition; accepted cohort unchanged'},indent=2)+'\n')
PY
# Reuse the exact accepted CRC cohort's compiler/tools, avoiding a simultaneous
# config or feature-metadata change. Controller also hashes this wrapper recipe.
if ! bash /work/recipe/src/build-platform/recipes/mt6990-common-kernel.sh > "$A/native-compile.log" 2>&1; then
    tail -60 "$A/native-compile.log"
    exit 1
fi
python3 -I - "$S" "$L" "$A" <<'PY'
import hashlib,json,runpy,sys
from pathlib import Path
s,l,a=map(Path,sys.argv[1:]);m=runpy.run_path(str(s/'common/source/compose.py'));lock=json.loads((s/'mt6990/bsp-overlay.lock.json').read_text());actual=m['identity'](m['inventory'](l))
if actual!=lock['composed_inventory_sha256']:raise ValueError('source changed during out-of-tree compilation')
log=(a/'native-compile.log').read_text()
if 'warning:' in log or 'error:' in log:raise ValueError('new native compiler diagnostics require review against zero-warning baseline')
accepted=Path('/work/accepted/cohort');files=sorted(p for p in accepted.rglob('*') if p.is_file())
if len(files)!=20:raise ValueError('accepted CRC cohort inventory differs')
identical=[];different=[]
for p in files:
 n=p.relative_to(accepted).as_posix();out=a/n
 if not out.is_file() or hashlib.sha256(out.read_bytes()).hexdigest()!=hashlib.sha256(p.read_bytes()).hexdigest():different.append(n)
 else:identical.append(n)
report={'version':1,'target':'er701-6.18.44-sc-crc.1','complete-source-unchanged':True,'compiler-warning-count':0,'composed-source-inventory':actual,'identical-artifacts':identical,'different-artifacts':different,'bit-identical':not different,'accepted-cohort-modified':False,'hardware-qualified':False}
(a/'source-compiler-comparison.json').write_text(json.dumps(report,indent=2)+'\n')
if different:raise ValueError('composed source artifact differences require review: '+repr(different))
PY
