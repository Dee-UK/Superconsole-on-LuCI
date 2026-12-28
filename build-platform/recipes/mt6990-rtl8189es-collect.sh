#!/bin/bash
set -euo pipefail
I=/work/compiled
C=/work/recipe/src/platform/kernel/common
R="$C/wireless/rtl8189es"
A="$SCBUILD_ARTIFACTS"
python3 -I - "$I" "$R" "$A" <<'PY'
from pathlib import Path
import gzip,hashlib,json,shutil,struct,sys,tarfile
root,r,a=map(Path,sys.argv[1:]);lock=json.loads((r/'compiler-context.lock.json').read_text())
for name,row in lock['files'].items():
 p=root/name
 if not p.is_file() or p.is_symlink() or p.stat().st_size!=row['bytes'] or hashlib.sha256(p.read_bytes()).hexdigest()!=row['sha256']:raise ValueError('native compiler context differs: '+name)
x=json.loads((root/'context.json').read_text());integration=json.loads((r/'integration.lock.json').read_text())
if x['job']!=lock['compiler-job'] or x['original-job-status']!='failed' or x['original-spec']['source']['commit']!=lock['compiler-source-commit'] or x['original-spec']['env_sha256']!=lock['compiler-worker-definition-sha256']:raise ValueError('compiler origin differs')
if x['actual-postcompiler-source-inventory-sha256']!=integration['linux-with-native-eeprom-inventory-sha256'] or x['compiler-warning-count']!=0 or not x['compiler-output-and-complete-native-provider-gate-reached'] or not x['declared-precompiler-source-stages-accounted-for']:raise ValueError('source/compiler completion evidence differs')
if (root/'artifacts/kernel.release').read_text().strip()!=lock['kernel-release']:raise ValueError('native compiler release differs')
image=gzip.decompress((root/'artifacts/Image.gz').read_bytes());elf=(root/'work/output/vmlinux').read_bytes()
if image[56:60]!=b'ARM\x64' or ('Linux version '+lock['kernel-release']+' ').encode() not in image:raise ValueError('native ARM64 image identity differs')
if elf[:6]!=b'\x7fELF\x02\x01' or struct.unpack_from('<H',elf,18)[0]!=183:raise ValueError('native full ELF identity differs')
for p in (root/'artifacts').iterdir():
 if not p.is_file() or p.is_symlink():raise ValueError('unexpected compiler artifact')
 shutil.copyfile(p,a/('original-native-compile.log' if p.name=='native-compile.log' else p.name))
shutil.copyfile(root/'context.json',a/'compiler-context.json')
shutil.copyfile(root/'certificate-source.json',a/'certificate-source.json')
closure=Path('/work/module-closure');closure.mkdir()
with tarfile.open(a/'modules.tar.gz') as t:t.extractall(closure,filter='data')
PY
python3 -I "$C/tools/verify-cohort.py" --symvers "$A/Module.symvers" --modules /work/module-closure \
    --kernel-release 6.18.44-sc-mt6990.3 --config "$A/kernel.config" --output "$A/module-cohort-independent.json"
python3 -I "$C/tools/feature-manifest.py" --profile "$C/features/profiles/er701.json" \
    --profile-overlay "$C/features/profiles/er701-rtl8189es.overlay.json" \
    --config "$A/kernel.config" --cohort "$A/module-cohort.json" --output "$A/features.json"
python3 -I "$C/tools/export-regdb-certs.py" --tree "$I/source" --config "$A/kernel.config" --output /work/certs
cp /work/certs/* "$A/"
python3 -I - "$A" "$R" <<'PY'
from pathlib import Path
import json,sys
root,r=map(Path,sys.argv[1:]);a=json.loads((root/'module-cohort.json').read_text());b=json.loads((root/'module-cohort-independent.json').read_text());lock=json.loads((r/'compiler-context.lock.json').read_text())
if a!=b or a['module_count']!=111 or a['versioned_imports_matching']!=4655:raise ValueError('independent complete module closure differs')
f=json.loads((root/'features.json').read_text())['features']
if f['native-ppe']['state']!='not-selected' or not f['native-ppe']['configuration-requirements-met']:raise ValueError('shared Netfilter incorrectly selects native PPE')
if f['wireless-rtl8189es']['selection']!='selected' or '8189es' not in {m['name'] for m in f['wireless-rtl8189es']['required-modules']}:raise ValueError('native wireless consumer missing')
(root/'rtl-integrated-qualification.json').write_text(json.dumps({'version':1,'scope':'Independent source/compiler/provider qualification and corrected metadata collection; no recompilation',
 'compiler-origin-job':lock['compiler-job'],'original-job-status':'failed','original-failure-preserved':True,
 'complete-source-inventory-sha256':lock['complete-native-source-inventory-sha256'],'all-declared-precompiler-stages-accounted-for':True,
 'native-provider-modules':111,'matching-crc-imports':4655,'compiler-warning-count':0,'native-feature-selected':True,
 'full-kernel-link-qualified':True,'firmware-assembly-admitted':False,'hardware-qualified':False},indent=2)+'\n')
PY
printf '%s\n' 'Completed native RTL kernel/compiler products independently source/hash/provider verified and collected with corrected capability metadata.' \
    'Original compiler job remains failed at metadata publication; its full unmodified log, origin and source facts remain preserved.' \
    'No recompilation or hardware acceptance from this collection. Native clean compiler comparison and board/firmware qualification remain separate.' > "$A/BUILD-STATUS.txt"
