#!/bin/bash
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/ppe
A="$SCBUILD_ARTIFACTS"
L=/work/source/linux
O=/work/output
# Reuse the existing native API/object gate. It selects no active provider.
bash /work/recipe/src/build-platform/recipes/kernel-ppe-resources-compile.sh
python3 -I - "$P" "$L" "$A" <<'PY'
import hashlib,json,sys
from pathlib import Path
p,l,a=map(Path,sys.argv[1:]);lock=json.loads((p/'core/ipv4-source.lock.json').read_text());rows={}
for name,h in lock['owned'].items():
 src=p/'core'/name;data=src.read_bytes()
 if hashlib.sha256(data).hexdigest()!=h:raise ValueError('IPv4 trial source differs: '+name)
 out=(l/'drivers/net/mediatek-ppe'/name if name.startswith('mtk_ppe_native_hw.') else l/'include/linux'/name)
 if out.exists() or out.is_symlink():raise ValueError('trial source target already exists')
 out.write_bytes(data);rows[str(out.relative_to(l))]=h
for name in ['mtk_ppe_mdma_tx.h','mtk_ppe_mdma_entry.h']:
 src=p/'mdma'/name;out=l/'include/linux'/name
 if out.exists() or out.is_symlink():raise ValueError('MDMA target already exists')
 out.write_bytes(src.read_bytes());rows[str(out.relative_to(l))]=hashlib.sha256(src.read_bytes()).hexdigest()
(a/'ipv4-source.json').write_text(json.dumps({'version':1,'files':rows,'active-provider':False},indent=2)+'\n')
PY
cat > "$L/drivers/net/mediatek-ppe/mtk_ppe_ipv4_probe.c" <<'C'
#include <linux/compiler.h>
#include <linux/mtk_ppe_ipv4.h>
static int __used sc_ppe_trial_compile(const struct mtk_ppe_profile *profile,
    const struct mtk_ppe_ipv4_rule *rule, void *output, u32 words[4],
    u64 *bytes, u64 *packets, u16 *hash, u32 *bind)
{
    int ret = mtk_ppe_ipv4_prepare(profile, rule, output, 96);
    if (ret)
        return ret;
    *hash = mtk_ppe_ipv4_hash(&rule->original);
    *bind = mtk_ppe_ipv4_bind_word(profile, output, words[0]);
    mtk_ppe_mib_decode(profile, words, bytes, packets);
    return 0;
}
C
python3 -I "$P/core/prepare-flow-rule.py" --soc "$SC_KERNEL_SOC" --tree "$L" --receipt "$A/flow-rule-source.json"
python3 -I "$P/core/prepare-native-flow.py" --tree "$L" --receipt "$A/native-flow-source.json"
python3 -I "$P/core/prepare-native-ft.py" --soc "$SC_KERNEL_SOC" --tree "$L" --receipt "$A/native-ft-source.json"
make -C "$L" O="$O" -j"$SCBUILD_JOBS" drivers/net/mediatek-ppe/mtk_ppe_ipv4_probe.o drivers/net/mediatek-ppe/mtk_ppe_native_hw.o drivers/net/mediatek-ppe/mtk_ppe_flow_rule.o drivers/net/mediatek-ppe/mtk_ppe_native_flow.o drivers/net/mediatek-ppe/mtk_ppe_native_ft.o > "$A/ipv4-compile.log" 2>&1
cp "$O/drivers/net/mediatek-ppe/mtk_ppe_ipv4_probe.o" "$A/native-ipv4.o"
cp "$O/drivers/net/mediatek-ppe/mtk_ppe_native_hw.o" "$A/native-hardware-backend.o"
cp "$O/drivers/net/mediatek-ppe/mtk_ppe_flow_rule.o" "$A/native-flow-rule.o"
cp "$O/drivers/net/mediatek-ppe/mtk_ppe_native_flow.o" "$A/native-flow-engine.o"
cp "$O/drivers/net/mediatek-ppe/mtk_ppe_native_ft.o" "$A/native-ft-frontend.o"
python3 -I - "$A" <<'PY'
import json,sys
from pathlib import Path
p=Path(sys.argv[1]);log=(p/'ipv4-compile.log').read_text()
if 'warning:' in log or 'error:' in log:raise ValueError('native IPv4 diagnostics require review')
(p/'initial-trial-proof.json').write_text(json.dumps({'version':1,'resource-contract-version':3,'native-resource-ipv4-and-hardware-backend-objects':True,'native-flow-rule-parser-object':True,'native-flow-engine-object':True,'native-ft-frontend-object':True,'compiler-warning-count':0,'legacy-hnat-excluded':True,'active-provider':False,'full-kernel-or-module-link-qualified':False,'hardware-qualified':False},indent=2)+'\n')
PY
printf '%s\n' 'Native resource v3, IPv4 parser/backend and flow engine objects only. Native FT registration, host/MED integration, complete kernel link and a new trial cohort remain required. No hardware operation.' >> "$A/BUILD-STATUS.txt"
