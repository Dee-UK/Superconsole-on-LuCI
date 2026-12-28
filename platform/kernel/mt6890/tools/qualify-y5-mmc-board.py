#!/usr/bin/env python3
"""Complete declared native Y5 board stages inside one fresh compiler workspace."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess

BASE=Path(__file__).resolve().parents[1]
COMMON=BASE.parent/'common'
sha=lambda raw:hashlib.sha256(raw).hexdigest()


def qualify(tree, artifacts, work, lk):
    if work.exists():raise ValueError('preserve existing MMC board preparation')
    work.mkdir();dtc=tree.parents[1]/'output/scripts/dtc/dtc'
    old=artifacts/'kernel-native-board.dtb';baseline=old.read_bytes()
    if (artifacts/'mmc-final-board.json').exists():raise ValueError('existing MMC final board receipt')
    # This is the known generic native/memory board, not a second unit input.
    shutil.copyfile(old,artifacts/'kernel-pre-power-board.dtb')
    def run(tool,*args):
        subprocess.run(['python3','-I',str(COMMON/'tools'/tool),*map(str,args)],check=True)
    run('prepare-board-dt.py','--board',old,'--contract',BASE/'dts/y5-native-power-v2.contract.json',
        '--dtc',dtc,'--output',work/'power')
    power=work/'power/kernel-native-board.dtb'
    shutil.copyfile(power,artifacts/'kernel-power-board.dtb')
    shutil.copyfile(work/'power/native-board-dt.json',artifacts/'mmc-power-board-dt.json')
    run('prepare-board-dt.py','--board',power,'--contract',BASE/'dts/y5-lk-root-board.contract.json',
        '--dtc',dtc,'--output',work/'root')
    final=work/'root/kernel-native-board.dtb'
    shutil.copyfile(work/'root/native-board-dt.json',artifacts/'mmc-root-board-dt.json')
    run('check-power-domains.py','--dtb',final,'--binding',tree/'include/dt-bindings/power/mt6890-power.h',
        '--contract',BASE/'dts/y5-power-domains.contract.json','--output',artifacts/'mmc-power-links.json')
    run('check-lk-root-handoff.py','--dtb',final,'--config',artifacts/'kernel.config',
        '--inventory',BASE/'dts/y5-storage-reference.json','--contract',BASE/'dts/y5-lk-root.contract.json',
        '--lk-board-header',lk/'target/evb6890v1_64_cpe_emmc/include/boot_part.h','--out',artifacts/'mmc-lk-root-handoff.json')
    run('check-native-of-match.py','--dtb',final,'--vmlinux',tree.parents[1]/'output/vmlinux',
        '--table','msdc_of_ids','--node','/mmc@11230000','--node','/mmc@11240000',
        '--out',artifacts/'mmc-native-of-match.json')
    # Retain every earlier receipt and its intermediate bytes. The final cohort
    # explicitly references this last stage rather than relabelling old receipts.
    shutil.copyfile(final,old)
    run('dt-table.py','--dtb',old,'--output',artifacts/'kernel-native-board.dtimg',
        '--receipt',artifacts/'mmc-dt-framing.json')
    receipt={'version':1,'baseline-board-artifact':'kernel-pre-power-board.dtb',
        'baseline-board-sha256':sha(baseline),'power-board-artifact':'kernel-power-board.dtb',
        'power-normalization':'mmc-power-board-dt.json','root-normalization':'mmc-root-board-dt.json',
        'native-binding':'mmc-native-of-match.json','lk-root-input':'mmc-lk-root-handoff.json',
        'final-board-sha256':sha(old.read_bytes()),'power-consumer-runtime-proof':False,
        'complete-DT-schema-qualified':False,'firmware-admitted':False,'hardware-qualified':False}
    (artifacts/'mmc-final-board.json').write_text(json.dumps(receipt,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ['tree','artifacts','work','lk-source']:p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args();qualify(a.tree,a.artifacts,a.work,a.lk_source)
